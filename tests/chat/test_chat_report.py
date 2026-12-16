"""The report under a reply: what the chat changed this turn and what its plan listed but did not change. Code builds it
from the ledger, so it matches the Changes page, and it is never sent to the model. No model is called."""

import json

import pytest
from chatkit import UNIT, ScriptedChat, ctx_of, with_unit, call, events_of, planning, run_chat, summaries
from ledger_kit import make_ledger
from test_chat_plan import records_ws

from fact_extractor.chat import ChatStore
from fact_extractor.chat.conflict_runner import choice_of
from fact_extractor.chat.guards import made_ids, unmade
from fact_extractor.chat.plan import Step
from fact_extractor.chat.report import build
from fact_extractor.chat.history import model_history
from fact_extractor.ledger import Checker
from fact_extractor.llm import DecisionCall, Predicted


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


class FakePredicates:
    """A DecisionsClient that gives every question the probability of the existing fact's text found in it (0.05 otherwise)."""

    model = "gpt-6-luna"

    def __init__(self, by_text):
        self.by_text = by_text

    async def predicates(self, inputs, questions):
        probs = {name: next((v for k, v in self.by_text.items() if k in q), 0.05) for name, q in questions.items()}
        return Predicted(probs, DecisionCall("gpt-6-luna", 0.0, 300))


def edit(cid="e1", fid="f_d1", text="Bids due March 20"):
    return call("edit_fact", cid, fact_id=fid, text=text, values_removed=True, reason="moved")


def propose(*ids):
    return call("propose_plan", "p1", steps=["Change it", "Answer"], changes=[{"op": "edit", "id": i} for i in ids])


async def test_an_edit_the_chat_made_is_in_the_report_worded_like_the_changes_page(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat([edit()], ["Done."]), "Bids are due March 20")
    message = events[-1]["message"]
    assert set(message["report"]) == {"changed", "not_made"} and message["report"]["not_made"] == []
    [row] = message["report"]["changed"]
    page = next(r for r in ws.corrections() if r["id"] == row["id"])
    assert row == page and row["op"] == "edit" and row["source"] == "chat" and row["fact_id"] == "f_d1"
    assert row["before"]["text"] == "Bids due March 3" and row["fact_text"] == "Bids due March 20"
    assert ChatStore(ws.bid).messages()[-1]["report"] == message["report"]
    assert json.dumps(message["report"])  # plain JSON


async def test_a_turn_that_changes_nothing_has_no_report(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat(["Nothing to change."]), "hello")
    assert "report" not in events[-1]["message"] and "report" not in ChatStore(ws.bid).messages()[-1]
    assert "report" not in next(e for e in events_of(ws) if e["event"] == "assistant_message")


async def test_the_chat_never_sends_the_report_back_to_the_model(ws, svc):
    await run_chat(ws, svc, ScriptedChat([edit()], ["Done."]), "Bids are due March 20")
    assert "report" in ChatStore(ws.bid).messages()[-1]
    model = ScriptedChat(["ok"])
    await run_chat(ws, svc, model, "and now?")
    sent = [m for m in model.seen[0] if m["role"] != "system"]  # the conversation: the old turn and the new message
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert "not_made" not in json.dumps(sent) and "fact_text" not in json.dumps(sent)
    assert all(set(m) == {"role", "content"} for m in model_history(ChatStore(ws.bid).messages()))


async def test_a_listed_change_that_was_never_made_is_not_made_with_its_label(tmp_path, svc):
    ws = records_ws(tmp_path)
    model = ScriptedChat([propose("f_open")], ["It is changed."], ["It is changed, I promise."])
    events = await run_chat(ws, svc, model, "The RFP due date is June 17", planning("risky"))
    message = events[-1]["message"]
    assert message["report"] == {"changed": [], "not_made": [{"id": "f_open", "label": "Proposals are due June 10"}]}
    assert "Not changed, though the plan listed them: \u201cProposals are due June 10\u201d" in message["text"]
    logged = next(e for e in events_of(ws) if e["event"] == "assistant_message")
    assert logged["report"] == {"changed": [], "not_made": ["f_open"]}


async def test_a_change_made_and_one_not_made_are_both_reported(tmp_path, svc):
    ws = records_ws(tmp_path)
    model = ScriptedChat([propose("f_open", "f_note")], [edit("e1", "f_open", "Proposals are due June 17")], ["Done."], ["Done."])
    events = await run_chat(ws, svc, model, "The RFP due date is June 17", planning("never"))
    report = events[-1]["message"]["report"]
    assert [r["fact_id"] for r in report["changed"]] == ["f_open"]
    assert report["not_made"] == [{"id": "f_note", "label": "We plan to submit by June 10"}]


async def test_a_change_the_ui_made_during_the_turn_is_not_the_chats(ws, svc):
    class UiEditsMidTurn(ScriptedChat):
        async def stream(self, messages, tools, **kw):
            if len(self.chat_calls) == 1:  # the customer edits another fact in the interface while the chat works
                ws.edit_fact("f_d2", {"text": "Bids due March 6"}, source="ui")
            async for item in super().stream(messages, tools, **kw):
                yield item

    events = await run_chat(ws, svc, UiEditsMidTurn([edit()], ["Done."]), "Bids are due March 20")
    assert [r["fact_id"] for r in events[-1]["message"]["report"]["changed"]] == ["f_d1"]
    assert ws.state().get("f_d2")["text"] == "Bids due March 6"
    ui_only = await run_chat(ws, svc, UiEditsMidTurn(["Nothing."]), "hello")
    assert "report" not in ui_only[-1]["message"]


async def test_a_conflict_the_consistency_check_raised_is_in_the_report(ws, svc):
    checker = Checker(client=FakePredicates({"Bids due March 3": 0.9}))
    model = ScriptedChat([call("add_fact", category="D", text="The buyer moved the bid deadline to March 20", citation_ids=[UNIT])],
                         ["Raised."])
    events = await run_chat(with_unit(ws), svc, model, "They moved the deadline", checker=checker)
    message = events[-1]["message"]
    rows = message["report"]["changed"]
    assert sorted(r["op"] for r in rows) == ["add", "raise"] and all(r["source"] == "chat" for r in rows)
    raised = next(r for r in rows if r["op"] == "raise")
    assert raised["conflict_id"] == message["conflict_ids"][0] and raised["conflict_title"]


async def test_a_resolve_and_a_delete_and_a_restore_are_reported(ws, svc):
    resolve = call("resolve_conflict", "r1", conflict_id="q:f_q1", option=1)
    events = await run_chat(ws, svc, ScriptedChat([resolve], ["Resolved."]), "Use the first option for the due date")
    [row] = [r for r in events[-1]["message"]["report"]["changed"] if r["op"] == "resolve"]
    assert row["choice"] and row["conflict_title"] == "Due date is given twice"
    gone = await run_chat(ws, svc, ScriptedChat([call("delete_fact", "d1", fact_id="f_r1", reason="no")], ["Gone."]), "Drop it")
    assert [r["op"] for r in gone[-1]["message"]["report"]["changed"]] == ["delete"]
    back = await run_chat(ws, svc, ScriptedChat([call("restore_fact", "u1", fact_id="f_r1")], ["Back."]), "Bring it back")
    [undone] = back[-1]["message"]["report"]["changed"]
    assert undone["op"] == "delete" and undone["undone"] is True and undone["undone_source"] == "chat"


async def test_a_write_by_the_page_or_a_conflict_run_during_the_turn_is_not_the_chats(ws, svc):
    ctx = ctx_of(ws, svc)
    ctx.log_start = len(ws.log())
    ws.edit_fact("f_d1", {"text": "Bids due March 20"}, source="chat")
    ws.tagging("r_x", "run_9").edit_fact("f_d3", {"text": "Questions due March 2"}, source="chat")
    ws.edit_fact("f_d3", {"text": "Questions due March 4"}, source="ui")
    ctx.plan, ctx.plan_changes = [Step("x")], {"f_d1", "f_d3"}
    assert made_ids(ctx) == {"f_d1"} and unmade(ctx) == ["f_d3"]


async def test_a_conflict_runs_report_lists_only_what_the_run_wrote(ws, svc):
    conflict = ws.raise_conflict("Two dates", "The dates differ.", ["f_d1", "f_d3"],
                                 options=[{"label": "Keep both", "text": "", "changes": []}, {"label": "Keep neither", "text": "", "changes": []}],
                                 source="chat")
    ws.resolve(conflict["id"], None, "Use March 20.", source="ui", run="run_9")
    run = ws.tagging(choice_of(ws, "run_9"), "run_9")
    ctx = ctx_of(run, svc)
    ctx.log_start = len(ws.log())
    run.edit_fact("f_d1", {"text": "Bids due March 20"}, source="chat")  # owned by the answer: the Changes page shows it with the answer
    ws.edit_fact("f_d3", {"text": "Questions due March 2"}, source="chat")  # a chat turn beside the run
    assert build(ctx, None) is None
