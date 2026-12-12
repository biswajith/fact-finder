"""What a winning fact points to (chat/winners.py, DECISIONS 9.28): when a lookup returns a replaced fact, one call works out
what the fact that replaced it needs looked up, and that search runs before the planner goes on. The chat model is scripted;
no model is called."""

from types import SimpleNamespace

from chatkit import JSON_PLAN, ScriptedChat, call, planning, run_chat, summaries
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat import ChatStore
from fact_extractor.chat.winners import pairs_in
from fact_extractor.settings import Settings

PLAN, RULE, CONTACT = "f_00000000a1", "f_00000000b2", "f_00000000c3"
FACTS = [
    {**fact(PLAN, "ACTION", "Send the security report to the engineer directly.", [cite("p1.1", 1, "send it to the engineer")]),
     "flags": ["replaced"], "replaced_by": RULE},
    fact(RULE, "X", "Contacting anyone but the named contact may disqualify the bidder.", [cite("p2.1", 2, "may disqualify")]),
    fact(CONTACT, "B", "The named contact is the procurement officer, Ann Lee.", [cite("p2.2", 2, "Ann Lee")]),
]
QUESTION = "How do we send the security report?"
OFF = Settings(compose_effort=None)  # no breakdown: the planner's first call is the first call


def logged(ledger, event):
    store = ChatStore(ledger.bid)
    return [e for e in store.events(store.sessions()[0]["session_id"]) if e["event"] == event]


async def test_a_replaced_fact_in_a_lookup_has_its_winner_followed_before_the_planner_goes_on(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("get_fact", "g", fact_id=PLAN)], ["Who is the named contact?\n"], [JSON_PLAN],
                         ["Done."], ["Done."], ["Done."])
    events = await run_chat(ledger, summaries(), model, QUESTION, planning("never"), settings=OFF)
    follow = model.chat_calls[1]
    assert follow.tools == () and follow.effort == "low"  # reasoning, no tools (DECISIONS 9.4)
    asked = follow.messages[-1]["content"]
    assert asked.startswith(f"The question: {QUESTION}") and "Won: Contacting anyone but the named contact" in asked
    planner = model.seen[2]  # the planner's next round sees the search and the note
    found = [m for m in planner if m["role"] == "tool"][-1]["content"]
    assert '"query": "Who is the named contact?"' in found and CONTACT in found
    assert any(m["role"] == "system" and f"[{PLAN}] was replaced by [{RULE}]" in m["content"] for m in planner)
    assert "Looked up what replaced facts point to" in [e.get("label") for e in events if e["type"] == "tool"]
    assert logged(ledger, "winners")[0] == {**logged(ledger, "winners")[0], "pairs": [[PLAN, RULE]],
                                            "questions": ["Who is the named contact?"]}


async def test_it_runs_once_a_turn_and_not_for_facts_that_are_current(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("get_fact", "g", fact_id=CONTACT)], [call("get_fact", "g2", fact_id=PLAN)], [""],
                         [call("get_fact", "g3", fact_id=PLAN)], [JSON_PLAN], ["Done."], ["Done."], ["Done."])
    await run_chat(ledger, summaries(), model, QUESTION, planning("never"), settings=OFF)
    efforts = [c.effort for c in model.chat_calls]
    assert efforts[:4] == [None, None, "low", None] and efforts.count("low") == 1  # a current fact calls nothing; once only
    assert logged(ledger, "winners")[0]["questions"] == []  # no questions: no search, the planner goes on


async def test_a_failed_call_leaves_the_planner_as_it_was(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat([call("get_fact", "g", fact_id=PLAN)], RuntimeError("down"), [JSON_PLAN], ["Done."], ["Done."])
    events = await run_chat(ledger, summaries(), model, QUESTION, planning("never"), settings=OFF)
    assert events[-1]["type"] == "done" and "error" not in [e["type"] for e in events]


async def test_a_replaced_fact_in_the_breakdowns_search_is_followed_when_the_planner_looks_nothing_up(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    model = ScriptedChat(["How is the security report sent?\n"], ["Who is the named contact?\n"], [JSON_PLAN],
                         ["Done."], ["Done."], ["Done."])
    await run_chat(ledger, summaries(), model, QUESTION, planning("never"), settings=Settings(compose_effort=None, chat_breakdown=True))
    assert [c.tools == () for c in model.chat_calls[:3]] == [True, True, False]  # breakdown, winners, then the planner
    assert "Won: Contacting anyone but the named contact" in model.chat_calls[1].messages[-1]["content"]
    found = [m for m in model.seen[2] if m["role"] == "tool"][-1]["content"]
    assert '"query": "Who is the named contact?"' in found and CONTACT in found
    assert CONTACT in logged(ledger, "winners_found")[0]["fact_ids"]


def test_a_fact_the_team_added_is_a_replaced_fact_or_a_winner_like_any_other(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    added = ledger.add({"text": "Reports go to the procurement officer only.", "category": "X"})["fact_id"]

    def replace(fact_id, other):
        change = [{"op": "edit", "fact_id": fact_id, "fields": {"flags": ["replaced"]}, "add_flag": "replaced"}]
        options = [{"label": "Use the other", "text": "", "changes": change}, {"label": "Keep both", "text": "", "changes": []}]
        cid = ledger.raise_conflict("Two readings", "They differ.", [fact_id, other], options=options, source="chat")["id"]
        ledger.resolve(cid, None, None, options=[0], source="ui")

    replace(added, CONTACT)  # the added fact is the one that was replaced
    replace(RULE, added)  # the added fact is the one that won
    s = SimpleNamespace(ctx=SimpleNamespace(ledger=ledger))
    found = pairs_in(s, [{"fact": {"fact_id": added}}, {"fact": {"fact_id": RULE}}], set())
    assert [(f["fact_id"], w["fact_id"]) for f, w in found] == [(added, CONTACT), (RULE, added)]
