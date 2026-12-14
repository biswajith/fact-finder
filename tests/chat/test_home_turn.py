"""One message to the Bids-page chat: with no bid in context, with one, and with several. The model is scripted."""

from chatkit import ScriptedChat, call, types
from homekit import Home, lookup, two_bids

from fact_extractor.chat.home import home_chat
from fact_extractor.chat.home.combine import TOTAL_CHARS, blocks_text
from fact_extractor.chat.home.lookups import Found
from fact_extractor.llm import ModelUnavailable


async def run(h: Home, text: str, *context: str) -> list[dict]:
    return [e async for e in home_chat(h.agent, text, [*context])]


def stored(h: Home) -> list[dict]:
    return h.agent.store.messages()


# --- no bid in context ------------------------------------------------------------------------------


async def test_with_no_bid_the_two_home_tools_are_offered_and_the_home_prompt_is_used(tmp_path):
    model = ScriptedChat([call("list_bids", keys=["proposal.due"])],
                         ["Alpha is due March 3 2027.\n[[source:alpha/f_a2]]\n[[source:beta/f_zz]]\n[[timeline:f_a2,f_b2]]"])
    h = two_bids(tmp_path, model)
    events = await run(h, "What is due when?")
    assert model.tools == [["list_bids", "get_company_rules"]] * 2
    first = model.seen[0]
    assert "Bids page" in first[0]["content"] and "list_bids" in first[1]["content"] and first[-1]["content"] == "What is due when?"
    tool_result = next(m for m in model.seen[1] if m["role"] == "tool")["content"]
    assert "f_a2" in tool_result and "f_b2" in tool_result
    assert types(events) == ["tool", "text", "done"]
    tool = next(e for e in events if e["type"] == "tool")
    assert (tool["name"], tool["ok"]) == ("list_bids", True)
    done = events[-1]["message"]
    assert events[-1]["type"] == "done" and done["context"] == []
    assert done["text"] == "Alpha is due March 3 2027.\n[[source:alpha/f_a2]]"  # the unknown fact and the timeline are gone
    assert [m["role"] for m in stored(h)] == ["user", "assistant"] and stored(h)[1]["text"] == done["text"]


async def test_a_bad_list_bids_call_goes_back_to_the_model_and_the_answer_follows(tmp_path):
    model = ScriptedChat([call("list_bids", status="done")], ["There are two narrative proposals."])
    h = two_bids(tmp_path, model)
    events = await run(h, "How many?")
    assert [e["ok"] for e in events if e["type"] == "tool"] == [False]
    assert "bad arguments: status" in next(m for m in model.seen[1] if m["role"] == "tool")["content"]
    assert events[-1]["message"]["text"] == "There are two narrative proposals."


async def test_after_four_rounds_of_the_tool_one_call_with_it_switched_off_writes_the_answer(tmp_path):
    model = ScriptedChat(*[[call("list_bids")] for _ in range(4)], ["Here is the list."])
    h = two_bids(tmp_path, model)
    events = await run(h, "Everything please")
    assert len(model.chat_calls) == 5 and [c.allow_tools for c in model.chat_calls] == [True] * 4 + [False]
    assert events[-1]["message"]["text"] == "Here is the list."


# --- bids in context -------------------------------------------------------------------------------


async def test_each_bids_lookups_see_only_its_own_facts_and_the_answer_holds_both_blocks(tmp_path):
    model = ScriptedChat(*lookup("Alpha is due March 3 (f_a2)"), *lookup("Beta is due May 10 (f_b2)"),
                         ["They differ.\n[[source:alpha/f_a2]]\n[[source:alpha/f_nope]]\n[[source:beta/f_a2]]\n[[source:beta/f_b2]]\n"
                          "[[open:beta]]\n[[summary:w_1]]"])
    h = two_bids(tmp_path, model)
    events = await run(h, "When are the proposals due?", "alpha", "beta")
    seen = [" ".join(str(m.get("content")) for m in call) for call in model.seen]
    assert all("Beta" not in s for s in seen[:3]) and "Alpha proposals are due" in seen[1]
    assert all("Alpha" not in s for s in seen[3:6]) and "Beta proposals are due" in seen[4]
    combine = model.seen[6]
    blocks = next(m["content"] for m in combine if "NARRATIVE PROPOSAL alpha" in str(m["content"]))
    assert "NARRATIVE PROPOSAL beta: Beta" in blocks and "Alpha is due March 3 (f_a2)" in blocks and "Beta is due May 10 (f_b2)" in blocks
    assert model.tools[6] == [] and combine[-1]["content"] == "When are the proposals due?"
    assert [e["text"] for e in events if e["type"] == "progress"] == ["Looking in Alpha", "Looking in Beta"]
    tools = [e for e in events if e["type"] == "tool"]
    assert [(t["bid"], t["label"].split(":")[0]) for t in tools] == [("alpha", "Alpha"), ("beta", "Beta")]
    assert events[-1]["message"]["text"] == "They differ.\n[[source:alpha/f_a2]]\n[[source:beta/f_b2]]\n[[open:beta]]"
    assert events[-1]["message"]["context"] == ["alpha", "beta"]
    assert [m["context"] for m in stored(h)] == [["alpha", "beta"]] * 2


async def test_a_change_the_model_tries_in_the_lookups_is_refused_and_nothing_is_written(tmp_path):
    model = ScriptedChat([call("edit_fact", fact_id="f_a1", text="Alpha is the buyer, changed")], ["Looked."],
                         ['{"steps": ["Answer"], "findings": "Nothing changed"}'], ["Open Alpha to change this.\n[[open:alpha]]"])
    h = two_bids(tmp_path, model)
    ledger = h.ledger_of("alpha")
    before = list(ledger.log())
    events = await run(h, "Change the buyer to Zed", "alpha")
    tool = next(e for e in events if e["type"] == "tool")
    assert tool["ok"] is False and tool["name"] == "edit_fact"
    assert h.ledger_of("alpha").log() == before == []
    assert "changed" not in next(f for f in h.ledger_of("alpha").state().facts if f["fact_id"] == "f_a1")["text"]
    assert events[-1]["message"]["text"] == "Open Alpha to change this.\n[[open:alpha]]"


async def test_one_bid_in_context_is_looked_up_and_answered_with_its_block_alone(tmp_path):
    model = ScriptedChat(*lookup("Due March 3"), ["Alpha is due March 3.\n[[source:alpha/f_a2]]"])
    h = two_bids(tmp_path, model)
    events = await run(h, "When is Alpha due?", "alpha")
    assert len(model.chat_calls) == 4
    combine = " ".join(str(m["content"]) for m in model.seen[3])
    assert "NARRATIVE PROPOSAL alpha" in combine and "NARRATIVE PROPOSAL beta" not in combine
    assert events[-1]["message"]["text"].endswith("[[source:alpha/f_a2]]")


async def test_a_cite_of_a_bid_outside_the_context_is_dropped(tmp_path):
    model = ScriptedChat(*lookup("Due March 3"), ["x\n[[source:beta/f_b2]]\n[[open:beta]]\n[[source:alpha/f_a2]]"])
    events = await run(two_bids(tmp_path, model), "Q", "alpha")
    assert events[-1]["message"]["text"] == "x\n[[source:alpha/f_a2]]"


async def test_the_earlier_turns_sent_are_those_with_the_same_bids_in_context(tmp_path):
    model = ScriptedChat(*lookup("a"), ["First answer."], *lookup("b"), ["Second answer."], *lookup("c"), *lookup("d"), ["Third."])
    h = two_bids(tmp_path, model)
    await run(h, "first question", "alpha")
    await run(h, "second question", "alpha")
    await run(h, "third question", "alpha", "beta")
    said = [" ".join(str(m.get("content")) for m in call) for call in model.seen]
    assert "first question" in said[4] and "First answer." in said[4]  # turn 2 is sent turn 1
    assert "first question" not in said[8] and "second question" not in said[8]  # turn 3 has other bids: nothing of them is sent
    assert "third question" in said[8] and "third question" in said[14]


# --- failures --------------------------------------------------------------------------------------------


async def test_a_failing_model_still_ends_with_done_and_stores_the_error(tmp_path):
    for context in ((), ("alpha",)):
        h = two_bids(tmp_path / "_".join(context or ("none",)), ScriptedChat(ModelUnavailable("the model is down")))
        events = await run(h, "Anything?", *context)
        assert types(events)[-2:] == ["error", "done"] and events[-2]["message"] == "the model is down"
        assert events[-1]["message"]["text"] == "the model is down"
        assert [m["role"] for m in stored(h)] == ["user", "assistant"]


async def test_a_failure_in_the_answer_after_the_lookups_still_ends_with_done(tmp_path):
    h = two_bids(tmp_path, ScriptedChat(*lookup("a"), RuntimeError("boom")))
    events = await run(h, "Q", "alpha")
    assert types(events)[-2:] == ["error", "done"] and events[-1]["message"]["text"] == "RuntimeError: boom"


# --- isolation ------------------------------------------------------------------------------------------------


async def test_a_turn_writes_the_home_conversation_and_no_bid_gets_a_session(tmp_path):
    model = ScriptedChat(*lookup("a"), *lookup("b"), ["ok"])
    h = two_bids(tmp_path, model)
    await run(h, "Q", "alpha", "beta")
    assert list(h.layout.home_chat.glob("s_*.jsonl"))
    for row in h.rows:
        chat = h.layout.bid(row.bid_id).chat
        assert not chat.exists() or not list(chat.glob("*"))
    log = [__import__("json").loads(line) for p in h.layout.home_chat.glob("s_*.jsonl") for line in p.read_text().splitlines()]
    assert {"user_message", "llm_call", "tool", "assistant_message", "turn_end", "home_bid"} <= {e.get("event") for e in log}


def test_five_bids_fit_a_fixed_budget():
    found = [Found(f"b{n}", f"Bid {n}", [("search", '{"hits": ["' + "x" * 200_000 + '"]}')] * 3, "f" * 5000) for n in range(5)]
    text = blocks_text(found)
    assert len(text) <= TOTAL_CHARS + 5 * 200 and all(f"NARRATIVE PROPOSAL b{n}: Bid {n}" in text for n in range(5))
    one = blocks_text(found[:1])
    assert TOTAL_CHARS < len(one) + 1 and len(one) <= TOTAL_CHARS + 200


async def test_each_bids_block_starts_with_its_own_record_and_the_reading_flag_is_that_bids(tmp_path):
    model = ScriptedChat(*lookup("Alpha is due March 3 (f_a2)"), *lookup("Beta is due May 10 (f_b2)"), ["Done."])
    h = two_bids(tmp_path, model)
    h.reading_ids.add("beta")
    await run(h, "When are the proposals due?", "alpha", "beta")
    blocks = next(m["content"] for m in model.seen[6] if "NARRATIVE PROPOSAL alpha" in str(m["content"]))
    alpha, beta = blocks.split("=== NARRATIVE PROPOSAL beta")
    for block in (alpha, beta):
        assert block.split("\n", 2)[1] == "RECORD" and block.index("RECORD") < block.index("FINDINGS")
    assert '"due":{"value":"2027-03-03","source":"details"' in alpha and '"status":"ready"' in alpha and '"due":{"value":"2027-05-10"' not in alpha
    assert '"due":{"value":"2027-05-10","source":"details"' in beta and '"status":"reading"' in beta
    assert '"today":"' in alpha and '"file"' not in alpha and '"pages"' not in alpha


def test_the_record_is_counted_in_the_budget_and_is_cut_to_a_third():
    record = '{"documents":[' + ",".join(['{"no":1,"label":"' + "d" * 50 + '"}'] * 5000) + "]}"
    found = [Found(f"b{n}", f"Bid {n}", [("search", '{"hits": ["' + "x" * 200_000 + '"]}')] * 3, "f" * 5000, record) for n in range(5)]
    text = blocks_text(found)
    assert len(text) <= TOTAL_CHARS + 5 * 200 and text.count("\nRECORD\n") == 5 and text.count("\nFINDINGS\n") == 5
    assert len(blocks_text(found[:1])) <= TOTAL_CHARS + 200
    assert len(blocks_text([Found("b", "Bid", [], "", "{}")])) < 200
