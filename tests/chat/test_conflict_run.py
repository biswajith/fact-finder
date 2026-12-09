"""The run that applies a customer's answer to a conflict (chat/conflict_message.py, chat/conflict_spec.py): its message, its closing
line, its restricted tools, the tag on what it writes and the guard once the answer is taken back. The model is scripted."""

import json
import sys
from pathlib import Path

import pytest
from chatkit import NO_COMPOSE, ScriptedChat, call, ctx_of, make_ledger, summaries, use
from ledger_kit import cite, fact

from fact_extractor.bid.conflicts import conflict_json
from fact_extractor.bid import keys as K
from fact_extractor.chat import Agent
from fact_extractor.chat.conflict_message import closing, malformed, message
from fact_extractor.chat.conflict_spec import CONFLICT_TOOLS, TAKEN_BACK, Answer, conflict_spec
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.headless import HeadlessTurn
from fact_extractor.chat.holder import ModelHolder
from fact_extractor.chat.prompt import CONFLICT_DECISION
from fact_extractor.chat.tools import TOOLS
from fact_extractor.chat.tools_write import OPEN_CONFLICT_NOTE, RECORDS_NOTE, OPEN_CONFLICT_NOTE_RESTRICTED, STALE_NOTE, STALE_NOTE_RESTRICTED
from fact_extractor.llm import Scripted

sys.path.insert(0, str(Path(__file__).parent))
from test_chat_values import FACTS as VALUE_FACTS, keyed  # noqa: E402

FACTS = [
    fact("f_a", "S", "Proposals are due on 3 March", [cite("p1.1", 1, "Proposals are due on 3 March.")]),
    fact("f_b", "S", "The schedule closes the bid on 10 March", [cite("p2.1", 2, "Bids close 10 March.")]),
]
UNOFFERED = ("resolve_conflict", "raise_conflict", "ask_customer", "restore_fact")
SOURCES = [{"fact_id": "f_a", "doc_label": "the RFP", "page": "1", "text": "Proposals are due on 3 March.", "said": ""},
           {"fact_id": "f_b", "doc_label": "Addendum 1", "page": "", "text": "Bids close 10 March.",
            "said": "The buyer said this on the call of 2 July (Ann Lee)"}]
SOURCE_CONFLICT = {"id": "k_1", "origin": "check", "kind": "source", "title": "Two due dates", "description": "The dates differ.",
                   "options": [{"label": "3 March", "text": "Proposals are due on 3 March", "changes": [
                                   {"op": "delete", "fact_id": "f_b"}]},
                               {"label": "Keep both", "text": "", "changes": []}]}
TEAM_CONFLICT = {"id": "k_2", "origin": "team", "kind": "team", "title": "Due date", "description": "",
                 "options": [{"label": "Use the document", "text": "", "changes": [{"op": "retire", "key": "proposal.due"}]},
                             {"label": "Set it", "text": "", "changes": [{"op": "set_value", "key": "proposal.due", "value": "10 March"},
                                                                         {"op": "edit", "fact_id": "f_a", "fields": {"text": "x"}}]}]}


def test_the_message_for_a_source_conflict_lists_its_sources_and_what_the_code_did_and_has_no_words():
    got = message(SOURCE_CONFLICT, SOURCES, picks=[0], own_words=None)
    assert got.splitlines()[:3] == ["Conflict k_1: Two due dates", "Question it asks: Which of these is right?", "The dates differ."]
    assert '- [f_a] the RFP, page 1: "Proposals are due on 3 March."' in got
    assert '- [f_b] Addendum 1 (The buyer said this on the call of 2 July (Ann Lee)): "Bids close 10 March."' in got
    assert '- "3 March": Proposals are due on 3 March\n  The code already deleted fact [f_b].' in got
    assert "The customer gave no words of their own." in got and got.endswith("Your last line must be exactly APPLIED or NOT APPLIED: <reason>.")


def test_the_message_for_a_team_conflict_with_words_names_each_change_and_a_pick_that_changed_nothing():
    got = message(TEAM_CONFLICT, [], picks=[1], own_words="  Use 10 March everywhere.  ")
    assert 'The code already set the value "proposal.due" to "10 March"; edited fact [f_a] (text = "x").' in got
    assert 'Their own words: "Use 10 March everywhere."' in got and "none of its facts is still in the bid" in got
    kept = message(SOURCE_CONFLICT, SOURCES, picks=[1], own_words="")
    assert 'The code changed nothing for this answer.' in kept and "no words of their own" in kept
    alone = message(SOURCE_CONFLICT, SOURCES, picks=[], own_words="Neither: it is 5 March.")
    assert "answered in their own words alone" in alone and '"Neither: it is 5 March."' in alone
    assert "retired the bid team's value" in message(TEAM_CONFLICT, [], picks=[0], own_words=None)


def test_closing_reads_the_last_line_and_fails_with_a_reason_for_anything_else():
    assert closing("Updated [f_b].\nAPPLIED\n") == (True, "")
    assert closing("Nothing states it.\n\nNOT APPLIED: the words do not say which date.  ") == (False, "the words do not say which date.")
    for bad in ("", "Done.", "APPLIED.", "NOT APPLIED:", "NOT APPLIED", "APPLIED\nAnd one more thing."):
        applied, reason = closing(bad)
        assert not applied and malformed(reason), bad
    assert "gave no reason" in closing("NOT APPLIED:")[1] and "empty" in closing("")[1]
    assert not malformed(closing("NOT APPLIED: unclear")[1])


def test_the_prompt_is_the_run_s_own_and_says_the_closing_line():
    assert CONFLICT_DECISION.startswith("You apply a customer's decision") and "`NOT APPLIED: <reason>`" in CONFLICT_DECISION


def _agent(ledger, model) -> Agent:  # type: ignore[no-untyped-def]
    return Agent(ledger, ModelHolder(Scripted()), model, settings=NO_COMPOSE)


def _spec(agent, tmp_path, live=lambda: True, **kw):  # type: ignore[no-untyped-def]
    return conflict_spec(agent, SOURCE_CONFLICT, SOURCES, answer=Answer([0], "Also fix the schedule.", "r_1", "run_9"),
                         log_path=agent.ledger.bid.folder / "conflict-runs" / "run_9.log.jsonl", live=live, **kw)


async def test_the_run_offers_only_its_tools_and_refuses_the_others_naming_only_those(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("resolve_conflict", "c1", conflict_id="k_1", option=0), call("raise_conflict", "c2", title="t"),
                          call("ask_customer", "c3", question="Which?")], ["NOT APPLIED: nothing to do"])
    result = await HeadlessTurn(_agent(ledger, model), _spec(_agent(ledger, model), tmp_path)).run()
    assert model.tools[0] == [t.name for t in TOOLS if t.name in CONFLICT_TOOLS] and not set(UNOFFERED) & set(model.tools[0])
    assert result.ok and [s["ok"] for s in result.steps] == [False, False, False] and ledger.log() == []
    offered = ", ".join(sorted(CONFLICT_TOOLS))
    for r, name in zip(json.loads(json.dumps(model.seen[1][-3:])), ("resolve_conflict", "raise_conflict", "ask_customer")):
        assert json.loads(r["content"])["error"] == f"{name} is not offered in this turn. The tools offered are: {offered}. Use only those."
    assert closing(result.text) == (False, "nothing to do")
    assert model.seen[0][0]["content"] == CONFLICT_DECISION and "Also fix the schedule." in model.seen[0][-1]["content"]


async def test_what_the_run_writes_carries_the_answer_and_the_run_and_the_ledger_it_came_from_does_not(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("edit_fact", "c1", fact_id="f_b", text="The schedule closes the bid on 3 March", reason="decision", values_removed=True),
                          call("delete_fact", "c2", fact_id="f_a", reason="decision")], ["Done.\nAPPLIED"])
    result = await HeadlessTurn(_agent(ledger, model), _spec(_agent(ledger, model), tmp_path)).run()
    assert [(e["op"], e["choice"], e["run"]) for e in result.written] == [("edit", "r_1", "run_9"), ("delete", "r_1", "run_9")]
    assert ledger.log() == list(result.written)
    ledger.edit_fact("f_a", {"text": "By hand"}, source="ui")  # the plain ledger tags nothing
    assert "choice" not in ledger.log()[-1] and "run" not in ledger.log()[-1]


async def test_a_write_after_the_answer_is_taken_back_is_refused_and_a_read_still_runs(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    live = {"on": True}
    model = ScriptedChat([call("search", "c0", query="due")], [call("edit_fact", "c1", fact_id="f_b", text="The schedule closes on 3 March", reason="r")],
                         [call("set_value", "c2", key="proposal.due", value="3 March", new=True, kind="decision")], ["NOT APPLIED: taken back"])
    agent = _agent(ledger, model)
    spec = _spec(agent, tmp_path, live=lambda: live["on"])
    original = spec.progress
    seen: list[str] = []

    def progress(event):  # type: ignore[no-untyped-def]
        if event.get("type") == "tool" and event["name"] == "search":
            live["on"] = False  # taken back after the first read
        seen.append(str(event.get("name")))

    spec.progress = progress
    result = await HeadlessTurn(agent, spec).run()
    assert original is None and [s["ok"] for s in result.steps] == [True, False, False] and ledger.log() == []
    assert json.loads(model.seen[2][-1]["content"])["error"] == TAKEN_BACK and "nothing may be written" in TAKEN_BACK


async def _decide(tmp_path, offered):  # type: ignore[no-untyped-def]
    """The note set_value gives when it decides a value an open conflict covers."""
    ledger = make_ledger(tmp_path / "d", [keyed("f_1", "portal.users", "40"), keyed("f_2", "portal.users", "40", level=2)])
    ledger.raise_conflict("Portal users unclear", "Which is right?", ["f_1", "f_2"],
                          options=[{"label": "A", "changes": []}, {"label": "B", "changes": []}], source="chat")
    ctx = ctx_of(ledger, summaries())
    ctx.offered, ctx.said = offered, "The portal users are 50."
    return (await use(ctx, "set_value", key="portal.users", value="50", kind="decision"))["note"]


async def test_the_notes_a_restricted_run_reads_name_no_tool_it_was_not_offered(tmp_path):
    for note in (STALE_NOTE_RESTRICTED, OPEN_CONFLICT_NOTE_RESTRICTED):
        assert not [n for n in UNOFFERED if n in note], note
    ledger = make_ledger(tmp_path, VALUE_FACTS, [conflict_json(c) for c in K.key_conflicts(K.values(VALUE_FACTS))])
    ctx = ctx_of(ledger, summaries())
    ctx.offered = frozenset(CONFLICT_TOOLS)
    ctx.said = "Update the user count to 75."
    with pytest.raises(ToolError) as e:
        await use(ctx, "set_value", key="portal.users", value="75", kind="update")
    assert "Change nothing for this key and say so in your closing line" in str(e.value) and "ask_customer" not in str(e.value)
    assert "payroll.users = 10; portal.users = 40" in str(e.value) and ctx.ambiguous_keys == []
    assert await _decide(tmp_path, offered=frozenset(CONFLICT_TOOLS)) == f"{RECORDS_NOTE} {OPEN_CONFLICT_NOTE_RESTRICTED}"


async def test_the_chat_s_own_notes_are_unchanged(tmp_path):
    assert "raise_conflict" in STALE_NOTE
    ledger = make_ledger(tmp_path, VALUE_FACTS, [conflict_json(c) for c in K.key_conflicts(K.values(VALUE_FACTS))])
    ctx = ctx_of(ledger, summaries())
    ctx.said = "Update the user count to 75."
    with pytest.raises(ToolError, match=r"Call ask_customer with kind \"value\""):
        await use(ctx, "set_value", key="portal.users", value="75", kind="update")
    assert ctx.ambiguous_keys == ["payroll.users", "portal.users"]
    assert await _decide(tmp_path, offered=None) == f"{RECORDS_NOTE} {OPEN_CONFLICT_NOTE}"
