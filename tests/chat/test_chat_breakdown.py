"""The question's parts (chat/breakdown.py, DECISIONS 9.25): a new question is broken into what its answer is made of, and
the parts are searched before the planner's first lookup. The chat model is scripted; no model is called."""

from chatkit import JSON_PLAN, ScriptedChat, planning, run_chat, summaries
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat import ChatStore
from fact_extractor.chat.breakdown import NOTE, parts_of
from fact_extractor.settings import Settings

ON = Settings(compose_effort=None, chat_breakdown=True)
ARR = {**fact("f_arr", "C", "The target ARR is $168,000.", [cite("p1.1", 1, "Target ARR: $168,000")]),
       "key": "opportunity.target-arr", "value": "$168,000"}
FACTS = [ARR, fact("f_law", "C", "The contract is governed by state law.", [cite("p2.1", 2, "Governing law")])]
QUESTION = "What is the contract value for the 3 year term?"
PARTS = "1. What is our target ARR for this opportunity?\n- Is there a discount for a 3-year commitment?\n"


def logged(ledger, event):
    store = ChatStore(ledger.bid)
    return [e for e in store.events(store.sessions()[0]["session_id"]) if e["event"] == event]


def test_the_parts_are_one_a_line_without_bullets_repeats_or_the_question():
    raw = f"- What is our target ARR?\n\n2) What is our target ARR?\n{QUESTION}\n" + "x" * 201 + "\n" + "\n".join(f"Q{n}?" for n in range(9))
    assert parts_of(raw, QUESTION) == ["What is our target ARR?", "Q0?", "Q1?", "Q2?", "Q3?", "Q4?"]


async def test_a_new_question_is_broken_into_parts_that_are_searched_before_the_first_lookup(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([PARTS], [JSON_PLAN], ["Done."], ["Done."], ["Done."])
    events = await run_chat(ledger, summaries(), model, QUESTION, planning("never"), settings=ON)
    first = model.chat_calls[0]
    assert first.tools == () and first.effort == "low"  # reasoning, no tools (DECISIONS 9.4)
    asked = first.messages[-1]["content"]
    assert "Values the bid records: opportunity.target-arr" in asked and asked.endswith(f"The question: {QUESTION}")
    planner = model.seen[1]  # the planner's first call sees the search of the question and its parts
    [found] = [m for m in planner if m["role"] == "tool"]
    assert '"query": "What is our target ARR for this opportunity?"' in found["content"] and "f_arr" in found["content"]
    note = NOTE.format(parts="What is our target ARR for this opportunity?; Is there a discount for a 3-year commitment?")
    assert {"role": "system", "content": note} in planner
    assert [e["label"] for e in events if e["type"] == "tool"][:1] == ["Looked up 2 parts of the question"]
    assert logged(ledger, "breakdown")[0]["parts"] == ["What is our target ARR for this opportunity?",
                                                       "Is there a discount for a 3-year commitment?"]
    calls = logged(ledger, "llm_call")
    assert [c["purpose"] for c in calls][:2] == ["breakdown", "plan_explore"] and calls[0]["effort"] == "low"


async def test_no_parts_or_a_failed_call_leave_the_planner_as_it_was(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([""], [JSON_PLAN], ["Done."], ["Done."], ["Done."])
    await run_chat(ledger, summaries(), model, "Who is the buyer?", planning("never"), settings=ON)
    assert not [m for m in model.seen[1] if m["role"] == "tool"]
    model = ScriptedChat(RuntimeError("down"), [JSON_PLAN], ["Done."], ["Done."], ["Done."])
    events = await run_chat(make_ledger(tmp_path / "b", FACTS), summaries(), model, QUESTION, planning("never"), settings=ON)
    assert events[-1]["type"] == "done" and "error" not in [e["type"] for e in events]


async def test_switched_off_there_is_no_breakdown_call(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([JSON_PLAN], ["Done."], ["Done."], ["Done."])
    await run_chat(ledger, summaries(), model, QUESTION, planning("never"), settings=Settings(compose_effort=None))
    assert model.chat_calls[0].tools != ()  # the first call is the planner's
    assert Settings.from_mapping({}).chat_breakdown and not Settings.from_mapping({"FACT_EXTRACTOR_CHAT_BREAKDOWN": "off"}).chat_breakdown


async def test_an_answer_to_a_waiting_plan_is_not_broken_down(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([PARTS], [JSON_PLAN], ["Done."], ["Done."], ["Done."], ["Done."])
    await run_chat(ledger, summaries(), model, QUESTION, planning("always"), settings=ON)  # the plan waits for a yes
    before = len(model.chat_calls)
    await run_chat(ledger, summaries(), model, "Yes, go ahead.", planning("always"), settings=ON)
    assert [c.effort for c in model.chat_calls[before:]].count("low") == 0 and model.chat_calls[before].tools != ()


def test_a_message_about_a_conflict_is_shown_the_conflict_in_place_of_earlier_questions():
    """A conflict card's words ("explain this") name nothing to search: the call sees the conflict and its sources, and the
    customer's earlier questions, which are about something else, are left out (2026-12-15)."""
    from types import SimpleNamespace

    from fact_extractor.chat.breakdown import asked_with

    ledger = SimpleNamespace(state=lambda: SimpleNamespace(values=[]))
    s = SimpleNamespace(ctx=SimpleNamespace(ledger=ledger), history=[{"role": "user", "content": "What is the page limit?"}],
                        user_text="Explain this more")
    conflict = {"title": "The notes and the RFP give different start dates",
                "sources": [{"doc_label": "Notes", "text": "Kick-off\n June 1."}, {"doc_label": "RFP", "text": "Work starts July 1."}]}
    asked = asked_with(s, conflict)
    assert "page limit" not in asked and "Earlier questions" not in asked
    assert "The question is about this conflict: The notes and the RFP give different start dates" in asked
    assert "- Notes: Kick-off June 1.\n- RFP: Work starts July 1." in asked and asked.endswith("The question: Explain this more")
    assert "Earlier questions in this conversation:\n- What is the page limit?" in asked_with(s)


async def test_a_conflict_click_searches_the_conflict_title_with_the_parts(tmp_path):
    from chatkit import Agent, chat

    from fact_extractor.chat.ask import ConflictTalk

    ledger = make_ledger(tmp_path, FACTS)
    cid = ledger.raise_conflict("Two values for the target ARR", "they differ", ["f_arr", "f_law"],
                                options=[{"label": "a"}, {"label": "b"}], source="chat")["id"]
    model = ScriptedChat([PARTS], [JSON_PLAN], ["Done."], ["Done."], ["Done."])
    agent = Agent(ledger, summaries(), model, planning("never"), None, ON)
    [e async for e in chat(agent, "Explain this more", ConflictTalk(cid, None))]
    asked = model.chat_calls[0].messages[-1]["content"]
    assert "The question is about this conflict: Two values for the target ARR" in asked and "The target ARR is $168,000." in asked
    [found] = [m for m in model.seen[1] if m["role"] == "tool"]
    assert found["content"].index('"query": "Two values for the target ARR"') < found["content"].index('"query": "Explain this more"')
