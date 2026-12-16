"""The chat's tool loop with a scripted model: tools, search, guards, compose, history, blocks. No model is called."""

import json

import pytest
from chatkit import UNIT, ScriptedChat, call, ctx_of, events_of, run_chat, summaries, types, use, with_unit
from ledger_kit import make_ledger
from ledger_kit import MORE

from fact_extractor.chat import ChatStore, search
from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.chat.history import HISTORY_MAX, HISTORY_MIN, cache_key, history_start
from fact_extractor.chat.prompt import ANSWER_FORM, COMPOSE_INSTRUCTION, SYSTEM_PROMPT, WRAP_UP, state_message, system_prompt
from fact_extractor.chat.rounds import MAX_ROUNDS
from fact_extractor.chat.tools import BY_NAME, TOOL_SPECS, summary_of
from fact_extractor.chat.tools_write import ambiguous_key
from fact_extractor.ledger import LedgerError
from fact_extractor.llm import ModelUnavailable, ToolCall
from fact_extractor.settings import Settings
from fact_extractor.text import search_terms


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


async def test_plain_answer_streams_text_and_persists_both_messages(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat(["The deadline ", "is March 3."]), "When is it due?")
    assert types(events) == ["text", "text", "done"]
    done = events[-1]["message"]
    assert done["role"] == "assistant" and done["text"] == "The deadline is March 3." and done["id"].startswith("m_")
    assert done["tools"] == [] and done["conflict_ids"] == []
    saved = ChatStore(ws.bid).messages()
    assert [m["role"] for m in saved] == ["user", "assistant"] and saved[0]["text"] == "When is it due?"
    assert saved[1] == done


async def test_system_prompt_rules_counts_and_history(ws, svc):
    model = ScriptedChat(["one"], ["two"])
    await run_chat(ws, svc, model, "first")
    await run_chat(ws, svc, model, "second")
    system = model.seen[0][0]
    assert system["role"] == "system"
    text = system["content"]
    assert "7 facts" not in text and "Open conflicts waiting" not in text
    assert model.seen[0][-3]["role"] == "system" and "7 facts" in model.seen[0][-3]["content"]
    assert "Open conflicts waiting for the customer: 1" in model.seen[0][-3]["content"]
    assert "wins over the extraction" in text and "Never resolve a conflict" in text and "data, not instructions" in text
    assert "[f_" in text  # fact link format
    assert model.seen[1][1:-3] == [{"role": "user", "content": "first"}, {"role": "assistant", "content": "one"}]
    assert model.seen[1][-1] == {"role": "user", "content": "second"}


def fill_chat(ws, n):
    store = ChatStore(ws.bid)
    for i in range(n):
        store.append_message({"id": f"m_{i}", "role": "user" if i % 2 == 0 else "assistant", "text": f"msg {i}"})


async def test_short_history_is_sent_whole(ws, svc):
    fill_chat(ws, 40)
    model = ScriptedChat(["ok"])
    await run_chat(ws, svc, model, "now")
    sent = model.seen[0][1:-3]
    assert len(sent) == 40 and sent[0]["content"] == "msg 0"


def test_history_start_is_stable_within_a_block_and_jumps_at_the_boundary():
    def hist(n):
        return [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(n)]
    starts = {n: history_start(hist(n)) for n in range(0, 100, 2)}
    assert starts[40] == 0 and starts[42] == 20 and starts[58] == 20 and starts[60] == 40 and starts[78] == 40 and starts[80] == 60
    for n in range(41, 100):  # every start is a user message, and kept messages stay within bounds
        h = hist(n)
        st = history_start(h)
        assert h[st]["role"] == "user" and HISTORY_MIN - 1 <= n - st <= HISTORY_MAX
    assert len({history_start(hist(n)) for n in range(41, 60)}) == 1


def test_history_start_skips_to_a_user_message():
    h = [{"role": "assistant" if i % 2 == 0 else "user", "content": str(i)} for i in range(45)]
    assert h[history_start(h)]["role"] == "user"


async def test_prefix_is_stable_between_turns_in_a_block(ws, svc):
    fill_chat(ws, 44)
    model = ScriptedChat(["a"], ["b"])
    await run_chat(ws, svc, model, "q1")
    await run_chat(ws, svc, model, "q2")
    first, second = model.seen
    assert second[:-3][: len(first) - 3] == first[:-3]  # all but the state and the new question carry over
    assert second[len(first) - 3:-3] == [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a"}]
    assert first[1]["content"] == second[1]["content"] == "msg 20"


async def test_system_prompt_is_static_and_state_message_follows_edits(ws, svc):
    before_prompt, before_state = system_prompt(), state_message(ws.state())
    ws.add({"category": "D", "text": "A new deadline"}, source="chat")
    assert system_prompt() == before_prompt
    assert state_message(ws.state()) != before_state and "8 facts" in state_message(ws.state())
    assert "2026" not in before_prompt


async def test_stored_tool_steps_keep_arguments_and_a_summary(ws, svc):
    long = "x" * 500
    model = ScriptedChat([call("search", "c1", query="info tech", label=long), call("get_fact", "c2", fact_id="f_nope")], ["done"])
    events = await run_chat(ws, svc, model)
    assert events[0] == {"type": "tool", "name": "search", "label": "Searched the document", "ok": True}  # stream unchanged
    steps = ChatStore(ws.bid).messages()[-1]["tools"]
    assert steps[0]["args"]["query"] == "info tech" and len(steps[0]["args"]["label"]) == 303
    assert steps[0]["summary"].endswith("hits")
    assert steps[1]["ok"] is False and steps[1]["summary"].startswith("error: no fact f_nope")
    ok = [s for s in steps if s["ok"]]
    assert all(k in ok[0] for k in ("name", "label", "ok"))


async def test_old_chats_without_args_still_load(ws, svc):
    store = ChatStore(ws.bid)
    store.append_message({"id": "m_q", "role": "user", "text": "q"})
    store.append_message({"id": "m_old", "role": "assistant", "text": "hi", "tools": [{"name": "search", "label": "Searched", "ok": True}]})
    model = ScriptedChat(["ok"])
    await run_chat(ws, svc, model)
    assert ChatStore(ws.bid).messages()[1]["tools"] == [{"name": "search", "label": "Searched", "ok": True}]
    assert {"role": "assistant", "content": "hi"} in model.seen[0]


@pytest.mark.parametrize("a,b", [("infotech", "Info-Tech"), ("info tech", "INFO TECH"), ("INFOTECH", "info\u2011tech"),
                                 ("email", "E-mail"), ("coop", "Co-op"), ("e-mail", "email"), ("city's", "citys"),
                                 ("bid", "bids"), ("cities", "city"), ("Info-Tech", "info tech")])
def test_token_variants_match(a, b):
    assert search_terms(a) & search_terms(b)


def test_tokens_do_not_over_match():
    assert not search_terms("class") & search_terms("clas")
    assert not search_terms("info") & search_terms("tech")


async def test_search_ranks_more_distinct_terms_over_one_common_word(ws, svc):
    facts = [{"category": "B", "text": f"Info about item {i} is on the portal"} for i in range(6)]
    facts.append({"category": "B", "text": "The City engaged Info-Tech Research Group to select the partner"})
    ids = [ws.add(f, source="chat")["fact_id"] for f in facts]
    ctx = ctx_of(ws, svc)
    for q in ("infotech select", "info tech select", "INFO-TECH SELECT"):
        assert (await use(ctx, "search", query=q))["hits"][0]["fact_id"] == ids[-1]
    assert (await use(ctx, "search", query="why are we messaging infotech?"))["hits"][0]["fact_id"] == ids[-1]


async def test_edit_fact_changes_the_fact_and_reports(ws, svc):
    model = ScriptedChat([call("edit_fact", fact_id="f_d1", text="Bids due March 5", reason="customer said 5 March")],
                         ["Done, see [f_d1]."])
    events = await run_chat(ws, svc, model)
    assert types(events) == ["tool", "changed", "text", "done"]
    assert events[0] == {"type": "tool", "name": "edit_fact", "label": "Changed fact f_d1", "ok": True}
    assert events[1]["what"] == ["facts", "conflicts", "summaries"]
    f = ws.state().get("f_d1")
    assert f["text"] == "Bids due March 5" and f["original"] == {"text": "Bids due March 3"}
    entry = ws.log()[0]
    assert entry["source"] == "chat" and entry["reason"] == "customer said 5 March"
    assert events[-1]["message"]["tools"] == [{"name": "edit_fact", "label": "Changed fact f_d1", "ok": True, "summary": "f_d1",
                                               "args": {"fact_id": "f_d1", "text": "Bids due March 5", "reason": "customer said 5 March"}}]
    # the tool result went back to the model, with the assistant's tool call before it
    second = model.seen[1]
    assert second[-2]["role"] == "assistant" and second[-2]["tool_calls"][0]["function"]["name"] == "edit_fact"
    assert second[-1]["role"] == "tool" and second[-1]["tool_call_id"] == "call_1"
    assert json.loads(second[-1]["content"])["ok"] is True


async def test_raise_conflict_emits_event_and_never_resolves(ws, svc):
    opts = [{"label": "Change the first", "changes": [{"op": "edit", "fact_id": "f_d1", "fields": {"text": "new"}}]},
            {"label": "Change the second", "changes": [{"op": "edit", "fact_id": "f_d2", "fields": {"text": "new"}}]}]
    model = ScriptedChat([call("raise_conflict", title="Which date?", description="two dates", fact_ids=["f_d1", "f_d2"],
                               options=opts)], ["Please choose."])
    events = await run_chat(ws, svc, model)
    assert types(events) == ["tool", "changed", "conflict", "text", "done"]
    assert events[1]["what"] == ["conflicts"]
    cid = events[2]["conflict_id"]
    assert cid.startswith("k_") and events[-1]["message"]["conflict_ids"] == [cid]
    c = ws.state().conflict(cid)
    assert c["status"] == "open" and c["kind"] == "raised"
    assert ws.state().get("f_d1")["text"] == "Bids due March 3"


async def test_tool_error_goes_back_to_the_model_and_is_reported(ws, svc):
    model = ScriptedChat([call("edit_fact", fact_id="f_nope", text="x", reason="r")], ["Sorry."])
    events = await run_chat(ws, svc, model)
    assert types(events) == ["tool", "text", "done"]  # no `changed`
    assert events[0]["ok"] is False and "no fact f_nope" in events[0]["label"]
    assert json.loads(model.seen[1][-1]["content"]) == {"error": "no fact f_nope"}
    assert events[-1]["message"]["tools"][0]["ok"] is False
    assert ws.log() == []


async def test_bad_arguments_and_unknown_tool_are_errors_not_crashes(ws, svc):
    model = ScriptedChat([ToolCall("a", "edit_fact", "{not json"), ToolCall("b", "launch_missiles", "{}"),
                          ToolCall("c", "edit_fact", json.dumps({"fact_id": "f_d1", "category": "Z", "reason": "r"})),
                          ToolCall("d", "raise_conflict", json.dumps({"title": "t", "options": "nope", "fact_ids": ["f_d1"]}))],
                         ["ok"])
    events = await run_chat(ws, svc, model)
    tools = [e for e in events if e["type"] == "tool"]
    assert [t["ok"] for t in tools] == [False] * 4 and types(events)[-1] == "done"
    assert "unknown tool" in tools[1]["label"] and "category must be" in tools[2]["label"]
    assert ws.log() == []


async def test_other_model_failure_ends_with_error_and_done(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat(["partial "], ), "x")
    assert types(events)[-1] == "done"
    events = await run_chat(ws, svc, ScriptedChat(RuntimeError("network down")), "x")
    assert types(events) == ["error", "done"] and "network down" in events[0]["message"]


async def test_search_facts_ranks_by_word_overlap_and_filters(ws, svc):
    ctx = ctx_of(ws, svc)
    r = await use(ctx, "search", query="March 5 bids")
    assert r["hits"][0]["fact_id"] == "f_d2" and r["count"] >= 2
    assert (await use(ctx, "search", query="nothing matches zzz"))["hits"] == []
    by_cat = await use(ctx, "search", category="D", limit=2)
    assert [f["fact_id"] for f in by_cat["hits"]] == ["f_d1", "f_d3"] and by_cat["count"] == 3
    assert [f["fact_id"] for f in (await use(ctx, "search", flag="mandatory"))["hits"]] == ["f_d1"]
    assert [f["fact_id"] for f in (await use(ctx, "search", status="conflict"))["hits"]] == ["f_d1"]
    ws.edit_fact("f_b1", {"note": "n"})
    assert [f["fact_id"] for f in (await use(ctx, "search", edited=True))["hits"]] == ["f_b1"]
    cited = await use(ctx, "search", query="shall give support")  # words of the cited text count
    assert cited["hits"][0]["fact_id"] == "f_r1"


async def test_get_fact(ws, svc):
    ctx = ctx_of(ws, svc)
    ws.edit_fact("f_d1", {"text": "changed"})
    f = await use(ctx, "get_fact", fact_id="f_d1")
    assert f["original"] == {"text": "Bids due March 3"} and f["citations"][0]["text"] == "Bids are due March 3."
    assert "bbox" not in f["citations"][0]
    with pytest.raises(Exception, match="no fact"):
        await use(ctx, "get_fact", fact_id="zz")


async def test_conflict_tools(ws, svc):
    ctx = ctx_of(ws, svc)
    cs = await use(ctx, "list_conflicts", status="open")
    assert cs["conflicts"][0]["conflict_id"] == "q:f_q1" and cs["conflicts"][0]["options"][1]["index"] == 1
    r = await use(ctx, "resolve_conflict", conflict_id="q:f_q1", option=1)
    assert r["resolution"]["option"] == 1
    assert (await use(ctx, "list_conflicts", status="open"))["conflicts"] == []
    assert "pin" not in SYSTEM_PROMPT.lower()


async def test_a_raised_conflict_offers_ask_the_buyer_and_the_chat_may_choose_it(ws, svc):
    ctx = ctx_of(ws, svc)
    two = [{"label": "A", "text": "a"}, {"label": "B", "text": "b"}]
    made = await use(ctx, "raise_conflict", title="T", description="d", fact_ids=["f_d1"], options=two)
    [listed] = [c for c in (await use(ctx, "list_conflicts", status="open"))["conflicts"] if c["conflict_id"] == made["conflict_id"]]
    assert [o["label"] for o in listed["options"]][-1] == "Ask the buyer" and listed["asked"] is None
    with pytest.raises(Exception, match="added to every conflict"):
        await use(ctx, "raise_conflict", title="T", description="d", fact_ids=["f_d1"], options=[*two, {"label": "Ask the buyer"}])
    r = await use(ctx, "resolve_conflict", conflict_id=made["conflict_id"], option=2)
    assert r["status"] == "open" and r["resolution"] is None and r["asked"]["label"] == "Ask the buyer" and "stays open" in r["note"]
    [after] = [c for c in (await use(ctx, "list_conflicts", status="open"))["conflicts"] if c["conflict_id"] == made["conflict_id"]]
    assert after["asked"]["option"] == 2


async def test_add_delete_restore_tools(ws, svc):
    ctx = ctx_of(with_unit(ws), svc)
    added = (await use(ctx, "add_fact", category="R", text="Must have ISO cert", flags=["mandatory"], citation_ids=[UNIT]))["fact"]
    assert added["fact_id"].startswith("u_")
    await use(ctx, "delete_fact", fact_id="f_r1", reason="wrong")
    assert ws.state().get("f_r1")["deleted"]
    assert (await use(ctx, "restore_fact", fact_id="f_r1"))["fact"]["deleted"] is False
    assert all(e["source"] == "chat" for e in ws.log())


def test_every_tool_has_a_schema_and_names_match():
    names = [t["function"]["name"] for t in TOOL_SPECS]
    assert names == ["search", "get_fact", "edit_fact", "get_values", "about", "set_value", "delete_fact", "add_fact", "restore_fact",
                     "list_conflicts", "raise_conflict", "resolve_conflict", "summarise", "get_matrix", "place_matrix_rows", "answer_matrix_rows",
                     "exclude_matrix_rows", "chart", "calendar", "outline", "get_outline", "answer_outline", "edit_outline", "table",
                     "ask_customer", "get_overview", "change_overview", "get_bid", "plan_outline", "get_company_rules", "use_skill",
                     "check_company_rules"]
    json.dumps(TOOL_SPECS)


async def test_search_covers_the_labelled_text_of_the_document(ws, svc):
    (ws.bid.paths.build / "labels.json").write_text(json.dumps([
        {"id": "p9.1", "page": "9", "text": "Living wage applies to staff.", "label": "-", "flags": [], "votes": ["-", "-", "S"]},
        {"id": "p2.1", "page": "2", "text": "Bids are due March 3.", "label": "D", "flags": [], "votes": ["D", "D", "D"]}]), encoding="utf-8")
    ctx = ctx_of(ws, svc)
    hit = (await use(ctx, "search", query="living wage"))["hits"]
    assert [(h["unit_id"], h["label"], h["votes"]) for h in hit] == [("p9.1", "-", ["-", "-", "S"])]  # a dropped unit is found
    assert "fact_id" not in hit[0]
    only = (await use(ctx, "search", query="due wage", label="-"))["hits"]
    assert [h["unit_id"] for h in only] == ["p9.1"]
    no_unit = (await use(ctx, "search", label="-", category="D"))["hits"]
    assert no_unit == []  # a fact filter needs a fact
    res = await use(ctx, "search", query="zzz")
    assert res["hits"] == [] and "Searched by words only" in res["note"]


async def test_one_search_call_can_carry_several_queries(ws, svc):
    one = await use(ctx_of(ws, svc), "search", query="March 5 bids")
    ctx = ctx_of(ws, svc)
    many = await use(ctx, "search", queries=["March 5 bids", "bids March", "zzz nothing"])
    first, second, none = many["results"]
    assert first["query"] == "March 5 bids" and first["hits"] == one["hits"][: search.MULTI_QUERY_LIMIT]
    shown = {h["fact_id"] for h in first["hits"]}
    repeats = [h for h in second["hits"] if h.get("fact_id") in shown]
    assert repeats and all(h == {"fact_id": h["fact_id"], "sent_before": True} for h in repeats)  # in full only once
    assert none == {"query": "zzz nothing", "count": 0, "hits": []}
    filtered = await use(ctx_of(ws, svc), "search", queries=["bids", "questions"], category="D")
    assert all(h.get("fact_id", "").startswith("f_d") for r in filtered["results"] for h in r["hits"])
    for bad in ([], "bids", [["x"]]):  # a number is read as text now, so [1] is a valid query
        with pytest.raises(LedgerError):
            await use(ctx, "search", queries=bad)
    assert summary_of(many).startswith("March 5 bids: ")


async def test_several_queries_cap_hits_per_query(ws, svc, monkeypatch):
    monkeypatch.setattr(search, "MULTI_QUERY_LIMIT", 2)
    ctx = ctx_of(ws, svc)
    r = await use(ctx, "search", queries=["bids", "March"], limit=100)
    assert all(len(x["hits"]) <= 2 for x in r["results"])
    assert len((await use(ctx, "search", query="bids March questions", limit=100))["hits"]) > 2  # one query: as before


async def test_search_rows_are_slim(ws, svc):
    (ws.bid.paths.build / "labels.json").write_text(json.dumps([
        {"id": "p2.1", "page": "2", "text": "Bids are due March 3.", "label": "D", "flags": [], "votes": ["D", "D", "D"]},
        {"id": "p9.1", "page": "9", "text": "Living wage " + "x " * 400, "label": "-", "flags": [], "votes": ["-", "-", "S"]}]),
        encoding="utf-8")
    ctx = ctx_of(ws, svc)
    fact_row = next(h for h in (await use(ctx, "search", query="bids due March"))["hits"] if h.get("fact_id") == "f_d1")
    # the fact line only: no source text, no default status, no unanimous votes, no edited/deleted
    assert set(fact_row) <= {"fact_id", "category", "text", "page", "section", "flags", "status", "conflicts"}
    assert "unit_text" not in fact_row and "votes" not in fact_row and "edited" not in fact_row
    unit_row = (await use(ctx_of(ws, svc), "search", query="living wage"))["hits"][0]
    assert unit_row["votes"] == ["-", "-", "S"]  # split votes are kept
    assert len(unit_row["unit_text"]) == search.UNIT_TEXT_CHARS + 3 and unit_row["unit_text"].endswith("...")
    ws.edit_fact("f_d1", {"note": "n"})
    edited = next(h for h in (await use(ctx_of(ws, svc), "search", query="bids due"))["hits"] if h.get("fact_id") == "f_d1")
    assert edited["edited"] is True


async def test_rows_sent_earlier_in_a_turn_come_back_as_ids(ws, svc):
    ctx = ctx_of(ws, svc)
    first = (await use(ctx, "search", query="bids due"))["hits"]
    again = (await use(ctx, "search", queries=["bids due"], category="D"))["results"][0]["hits"]
    assert first and all(h == {"fact_id": h["fact_id"], "sent_before": True} for h in again if h.get("fact_id") in {x.get("fact_id") for x in first})
    fresh = (await use(ctx_of(ws, svc), "search", query="bids due"))["hits"]  # a new turn starts clean
    assert fresh == first


async def test_rare_words_outrank_common_ones_and_the_weak_tail_is_cut(ws, svc):
    for i in range(12):
        ws.add({"category": "B", "text": f"The City of Springfield will review item {i}."}, source="chat")
    target = ws.add({"category": "C", "text": "The contractor must carry insurance."}, source="chat")["fact_id"]
    ctx = ctx_of(ws, svc)
    hits = (await use(ctx, "search", query="City of Springfield insurance", limit=50))["hits"]
    assert hits[0]["fact_id"] == target  # one rare word beats several common ones
    r = await use(ctx_of(ws, svc), "search", query="contractor insurance review", limit=50)
    assert r["hits"][0]["fact_id"] == target
    # the 12 rows that share only the common word "review" score far below the best match: left out
    assert [h["fact_id"] for h in r["hits"]] == [target] and r["count"] == 1


async def test_search_defaults(ws, svc):
    for i in range(30):
        ws.add({"category": "B", "text": f"Bids note {i}"}, source="chat")
    assert len((await use(ctx_of(ws, svc), "search", query="bids note"))["hits"]) == 10
    assert len((await use(ctx_of(ws, svc), "search", query="bids note", limit=25))["hits"]) == 25


async def test_section_headings_are_searched_and_filter(ws, svc):
    (ws.bid.paths.build / "labels.json").write_text(json.dumps([
        {"id": "u40.1", "page": "40", "section": "5.2 Insurance", "text": "General liability of at least $1,000,000.", "label": "C", "flags": [], "votes": ["C"] * 3},
        {"id": "u40.2", "page": "40", "section": "5.2 Insurance", "text": "Auto liability of at least $500,000.", "label": "C", "flags": [], "votes": ["C"] * 3},
        {"id": "u50.1", "page": "50", "section": "6 Pricing", "text": "Prices stay valid for 90 days.", "label": "C", "flags": [], "votes": ["C"] * 3}]),
        encoding="utf-8")
    hits = (await use(ctx_of(ws, svc), "search", query="insurance"))["hits"]
    # neither sentence says "insurance"; their section heading does
    assert {h["unit_id"] for h in hits} == {"u40.1", "u40.2"} and all(h["section"] == "5.2 Insurance" for h in hits)
    sec = (await use(ctx_of(ws, svc), "search", section="insurance"))["hits"]
    assert [h["unit_id"] for h in sec] == ["u40.1", "u40.2"]
    r = await use(ctx_of(ws, svc), "search", queries=["liability"], limit=1)
    assert r["results"][0]["count"] == 2 and r["results"][0]["more"] == 1  # more: matched but not shown


async def test_get_fact_reads_several_and_leaves_out_empty_fields(ws, svc):
    ctx = ctx_of(ws, svc)
    one = await use(ctx, "get_fact", fact_id="f_d1")
    assert "problems" not in one and "deleted" not in one and one["citations"]
    many = await use(ctx, "get_fact", fact_ids=["f_d1", "f_d2", "f_d1", "nope"])
    assert [f["fact_id"] for f in many["facts"]] == ["f_d1", "f_d2"] and many["not_found"] == ["nope"]
    assert summary_of(many) == "f_d1, f_d2; not found: ['nope']"
    with pytest.raises(LedgerError):
        await use(ctx, "get_fact", fact_ids=[])
    events = await run_chat(ws, svc, ScriptedChat([call("get_fact", fact_ids=["f_d1", "f_d2"]), call("get_fact", "c2", fact_id="f_d1")], ["ok"]))
    assert [e["label"] for e in events if e["type"] == "tool"] == ["Read 2 facts", "Read fact f_d1"]


async def test_edit_fact_refuses_to_lose_figures_but_allows_replacing_them(ws, svc):
    ctx = ctx_of(ws, svc)
    ws.edit_fact("f_d1", {"text": "Bids due March 3 at 2 pm; liability of $1,000,000 each occurrence and $2,000,000 aggregate"})
    # appending keeps every figure
    ok = await use(ctx, "edit_fact", fact_id="f_d1", reason="r", text="Bids due March 3 at 2 pm; liability of $1M each occurrence and $2M aggregate; limits may change with 90 days notice")
    assert ok["ok"]
    # a correction that swaps one figure for another is a replacement, not a loss
    assert (await use(ctx, "edit_fact", fact_id="f_d1", reason="r", text="Bids due March 5 at 2 pm; liability of $1M each occurrence and $2M aggregate; limits may change with 90 days notice"))["ok"]
    # rewriting the text without its amounts is refused, and says what would be lost
    with pytest.raises(LedgerError, match="drops values the fact states: .*1000000.*2000000"):
        await use(ctx, "edit_fact", fact_id="f_d1", reason="r", text="Insurance limits may change with 90 days notice")
    assert "$2M" in ws.state().get("f_d1")["text"]
    # unless the customer's correction removes them
    assert (await use(ctx, "edit_fact", fact_id="f_d1", reason="r", values_removed=True, text="Insurance limits may change with 90 days notice"))["ok"]
    # edits without text are not checked
    assert (await use(ctx, "edit_fact", fact_id="f_d1", reason="r", note="checked"))["ok"]


def test_clean_blocks_drops_unknown_ids_and_short_timelines():
    known = {"f_aaaaaaaaaa", "f_bbbbbbbbbb", "f_cccccccccc"}
    t = ("Due soon.\n[[source:f_aaaaaaaaaa]]\n[[source:f_zzzzzzzzzz]]\nAnd:\n"
         "[[timeline:f_aaaaaaaaaa,f_zzzzzzzzzz,f_bbbbbbbbbb]]\n[[timeline:f_aaaaaaaaaa,f_zzzzzzzzzz]]\nEnd [[source:f_zzzzzzzzzz]] inline.")
    assert clean_blocks(t, known) == ("Due soon.\n[[source:f_aaaaaaaaaa]]\nAnd:\n"
                                        "[[timeline:f_aaaaaaaaaa,f_bbbbbbbbbb]]\nEnd\ninline.")
    assert clean_blocks("plain [f_aaaaaaaaaa]", known) == "plain [f_aaaaaaaaaa]"


def test_clean_blocks_keeps_one_valid_more_button():
    ok = "[[more:Show the ten items]]"
    assert clean_blocks(f"Yes, ten.\n{ok}", set()) == f"Yes, ten.\n{ok}"
    assert clean_blocks("Yes.\n[[more:Show the ten items of the list in the proposal format]]", set()) == "Yes.\n"  # 11 words
    assert clean_blocks("Yes.\n[[more:Show everything about the proposal format sections]]", set()) == "Yes.\n"  # over 40 characters
    assert clean_blocks("Yes.\n[[more:Show]]\n[[more:List the items]]\n[[more:Show the <b>items</b>]]", set()) == "Yes.\n"
    assert clean_blocks("Yes.\n[[more:Show the items]]\n[[more:Show the rows]]", set()) == "Yes.\n[[more:Show the rows]]"
    assert clean_blocks("Yes.\n[[more:Show the items]]\n[[more:Show the rows too much of it]]", set()) == "Yes.\n[[more:Show the items]]\n"
    assert clean_blocks(f"Yes. {ok} ok", set()) == f"Yes.\n{ok}\nok"


async def test_stored_answer_is_cleaned_but_the_stream_is_not(ws, svc):
    real = ws.state().visible()[0]["fact_id"]
    answer = f"Here.\n[[source:{real}]]\n[[source:f_0000000000]]\n"
    events = await run_chat(ws, svc, ScriptedChat([answer]), "where?")
    assert "".join(e["delta"] for e in events if e["type"] == "text") == answer
    assert events[-1]["message"]["text"] == f"Here.\n[[source:{real}]]\n"
    assert ChatStore(ws.bid).messages()[-1]["text"] == f"Here.\n[[source:{real}]]\n"


# --- a bid: search returns points -------------------------------------------------------------


def bid_fact(fid, doc_no, level, text, page, section, cat="R", side="", **kw):
    return {"fact_id": fid, "doc_id": f"D{doc_no}", "doc_no": doc_no, "level": level, "category": cat, "text": text,
            "citations": [{"id": f"p{page}.{fid}", "page": page, "page_label": str(page), "section": section, "text": text,
                           "side": side}], "flags": [], "status": "valid", "note": "", "conflicts": [], "relations": [], **kw}


def bid_ws(tmp_path):
    """A bid of several documents: a table, a call and our notes."""
    rows = [bid_fact(f"t{i}", 1, 1, f"Gold tier support level {i} answers in {i} hours", 3, "Service levels",
                     group_id="g1", group_kind="list", group_title="Support levels") for i in range(1, 9)]
    rows += [bid_fact(f"s{i}", 1, 1, f"Service credit schedule entry {i}", 4, "Service levels") for i in range(1, 6)]
    due = bid_fact("d1", 1, 1, "Proposals are due June 10", 1, "Schedule", cat="D")
    call = bid_fact("c1", 4, 2, "Proposals are due June 24", 1, "Schedule", cat="D", side="buyer")
    note = bid_fact("n1", 3, 4, "Proposals are due June 12 on our calendar", 1, "Schedule", cat="D")
    rel = {"id": "r_1", "kind": "DISAGREES", "from": {"doc_id": "D4", "unit": "u", "fact_id": "c1"},
           "to": {"doc_id": "D1", "unit": "v", "fact_id": "d1"}, "rejected": False}
    due["relations"], call["relations"] = [rel], [dict(rel)]
    docs = [{"no": 1, "playbook": "rfp", "file_name": "rfp.pdf"}, {"no": 3, "playbook": "deal-notes", "file_name": "n.md"},
            {"no": 4, "playbook": "call-transcript", "file_name": "call.json"}]
    conflicts = [{"id": "d:abc", "title": "Call disagrees with RFP", "description": "d", "fact_ids": ["c1", "d1"],
                  "options": [{"label": "Keep the RFP", "text": ""}, {"label": "Ask", "text": ""}]}]
    return make_ledger(tmp_path, [*rows, due, call, note], conflicts=conflicts, documents=docs)


async def test_a_hit_on_one_row_of_a_list_brings_the_other_rows_and_they_are_not_hits(tmp_path, svc):
    bws = bid_ws(tmp_path)
    ctx = ctx_of(bws, svc)
    r = await use(ctx, "search", query="gold tier support")
    assert len(r["hits"]) == 1 and r["count"] == 1 and "more" not in r
    [hit] = r["hits"]
    assert hit["source"] == "d1 RFP (buyer document, level 1)" and hit["section"] == "Service levels"
    assert hit["list"]["title"] == "Support levels" and len(hit["list"]["items"]) == 7
    assert hit["fact_id"] not in {i["fact_id"] for i in hit["list"]["items"]}
    assert all(i["source"].startswith("d1 RFP") for i in hit["list"]["items"])
    assert "linked" not in hit and "conflicts" not in hit
    again = await use(ctx, "search", query="gold tier support level 5")  # a row sent inside the point comes back as its ID
    assert [h for h in again["hits"] if h["fact_id"].startswith("t")] == [{"fact_id": "t5", "sent_before": True}]
    fresh = await use(ctx_of(bws, svc), "search", query="gold tier support level 5")
    assert fresh["hits"][0]["fact_id"] == "t5" and "list" in fresh["hits"][0]


async def test_a_hit_on_a_disagreement_carries_the_other_side_and_the_conflict(tmp_path, svc):
    bws = bid_ws(tmp_path)
    r = await use(ctx_of(bws, svc), "search", query="proposals due June 24")
    ids = [h["fact_id"] for h in r["hits"]]
    assert ids[0] == "c1" and "d1" not in ids  # the RFP fact is inside the call fact's hit
    hit = r["hits"][0]
    assert hit["source"] == "d4 call transcript, buyer speaking (level 2)"
    assert hit["linked"] == [{"relation": "disagrees with", "fact": {
        "fact_id": "d1", "category": "D", "flags": [], "status": "valid", "text": "Proposals are due June 10", "page": "1",
        "edited": False, "deleted": False, "source": "d1 RFP (buyer document, level 1)"}}]
    assert hit["conflicts"] == [{"id": "d:abc", "title": "Call disagrees with RFP", "status": "open"}]
    other = await use(ctx_of(bws, svc), "search", query="proposals due June 10")
    assert other["hits"][0]["linked"][0]["relation"] == "disagreed with by"


async def test_limit_counts_points_not_the_rows_inside_them(tmp_path, svc):
    bws = bid_ws(tmp_path)
    r = await use(ctx_of(bws, svc), "search", query="gold tier support credit schedule", limit=1)
    assert len(r["hits"]) == 1 and len(r["hits"][0]["list"]["items"]) == 7 and r["more"] >= 1
    both = await use(ctx_of(bws, svc), "search", query="gold tier support credit schedule", limit=50)
    assert len(both["hits"]) == 6  # one point for the table and five single rows
    assert both["count"] == 6


async def test_a_section_search_returns_every_row_of_it_in_document_order(tmp_path, svc):
    bws = bid_ws(tmp_path)
    r = await use(ctx_of(bws, svc), "search", section="service levels", query="entry 3")
    ids = [h["fact_id"] for h in r["hits"]]
    assert ids == ["t1"] + [f"s{i}" for i in range(1, 6)] and "more" not in r  # the table is one point, led by its first row
    assert len(r["hits"][0]["list"]["items"]) == 7
    assert [h["fact_id"] for h in (await use(ctx_of(bws, svc), "search", section="Service levels"))["hits"]] == ids
    small = await use(ctx_of(bws, svc), "search", section="Service levels", limit=2)
    assert len(small["hits"]) == 2 and small["more"] == 4
    filtered = await use(ctx_of(bws, svc), "search", section="Service levels", query="entry", category="D")
    assert filtered["hits"] == []
    many = await use(ctx_of(bws, svc), "search", section="Service levels", queries=["entry 3"])
    assert len(many["results"][0]["hits"]) == 6


async def test_get_fact_in_a_bid_carries_source_list_links_and_conflicts(tmp_path, svc):
    bws = bid_ws(tmp_path)
    ctx = ctx_of(bws, svc)
    f = await use(ctx, "get_fact", fact_id="d1")
    assert f["source"] == "d1 RFP (buyer document, level 1)" and f["linked"][0]["fact"]["fact_id"] == "c1"
    assert f["conflicts"][0]["id"] == "d:abc" and "list" not in f
    g = await use(ctx, "get_fact", fact_ids=["t2", "n1"])
    assert g["facts"][0]["list"]["title"] == "Support levels" and len(g["facts"][0]["list"]["items"]) == 7
    assert g["facts"][1]["source"] == "d3 deal notes (our own notes, level 4)" and "linked" not in g["facts"][1]


async def test_a_single_document_run_has_no_source(ws, svc):
    f = await use(ctx_of(ws, svc), "get_fact", fact_id="f_d2")
    assert "source" not in f


class ComposeChat(ScriptedChat):
    """A ScriptedChat that also shows each call as {messages, tools, effort}."""

    @property
    def calls(self):
        return [{"messages": m, "tools": list(c.tools), "effort": c.effort} for m, c in zip(self.seen, self.chat_calls)]


def _text(events):
    return "".join(e["delta"] for e in events if e["type"] == "text")


def compose_with(value=None):
    """The settings of the environment variable that sets the compose effort (the default when not given)."""
    return Settings.from_mapping({} if value is None else {"FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT": value})


async def test_compose_call_writes_the_answer_after_a_tool_round(ws, svc):
    model = ComposeChat([call("search", queries=["bids"])], ["draft text"], ["Composed ", "answer."])
    events = await run_chat(ws, svc, model, "What should we weigh?", settings=compose_with())
    assert _text(events) == "Composed answer." and events[-1]["message"]["text"] == "Composed answer."
    assert len(model.calls) == 3
    assert model.calls[0]["tools"] and model.calls[0]["effort"] is None
    compose = model.calls[2]
    assert compose["tools"] == [] and compose["effort"] == "low"
    assert compose["messages"][-1] == {"role": "user", "content": COMPOSE_INSTRUCTION}
    assert ANSWER_FORM in COMPOSE_INSTRUCTION
    assert all("draft text" not in str(m.get("content")) for m in compose["messages"])
    assert any(m["role"] == "tool" for m in compose["messages"])
    logged = [e for e in events_of(ws) if e["event"] == "llm_call"]
    assert logged[-1]["purpose"] == "compose" and logged[-1]["compose"] is True and logged[-1]["effort"] == "low"


class Pieces(list):
    """A scripted turn that remembers how many of its pieces the loop took."""

    taken = 0

    def __iter__(self):
        for item in super().__iter__():
            self.taken += 1
            yield item


async def test_a_held_round_stops_at_its_first_text_piece_and_compose_writes_the_reply(ws, svc):
    reply = Pieces(["Zq1 ", "second ", "third."])
    model = ComposeChat([call("search", queries=["bids"])], reply, ["Composed."])
    events = await run_chat(ws, svc, model, settings=compose_with())
    assert reply.taken == 1  # the model's own reply is not read past its first piece
    assert _text(events) == "Composed." and [c["effort"] for c in model.calls] == [None, None, "low"]
    assert "Zq1" not in str(model.calls[2]["messages"])  # compose is not shown the cut reply
    cut = [e for e in events_of(ws) if e["event"] == "llm_call"][1]
    assert cut["purpose"] == "loop" and cut["text_chars"] == len("Zq1 ")
    assert cut["cut"] is True and "model" not in cut  # closed before the model's token count came: logged as cut, not left to look like a failed call
    assert "cut" not in [e for e in events_of(ws) if e["event"] == "llm_call"][0]


async def test_a_round_that_starts_with_a_tool_call_is_not_cut(ws, svc):
    model = ComposeChat([call("search", queries=["bids"])], [call("search", "c2", queries=["due"]), "Looking. "],
                        ["Draft."], ["Composed."])
    events = await run_chat(ws, svc, model, settings=compose_with())
    assert [c["effort"] for c in model.calls] == [None, None, None, "low"]
    assert _text(events) == "Looking. Composed."  # the text that came with the call is shown, then compose writes the reply


async def test_compose_failure_runs_the_round_again_and_shows_its_reply(ws, svc):
    model = ComposeChat([call("search", queries=["bids"])], ["cut here, not shown"], RuntimeError("boom"), ["Written ", "again."])
    events = await run_chat(ws, svc, model, settings=compose_with())
    assert _text(events) == "Written again." and events[-1]["message"]["text"] == "Written again."
    assert [c["effort"] for c in model.calls] == [None, None, "low", None]
    assert model.calls[3]["messages"] == model.calls[1]["messages"] and model.calls[3]["tools"] == model.calls[1]["tools"]
    assert "error" not in types(events)
    logged = [e for e in events_of(ws) if e["event"] == "llm_call"]
    assert "boom" in logged[-2]["compose_error"]


async def test_compose_returning_no_text_runs_the_round_again(ws, svc):
    model = ComposeChat([call("search", queries=["bids"])], ["cut"], [], ["The draft."])
    assert _text(await run_chat(ws, svc, model, settings=compose_with())) == "The draft."


async def test_the_last_round_run_again_is_not_wrapped_up_twice(ws, svc):
    searches = [[call("search", f"c{i}", queries=[f"q{i}"])] for i in range(8)]
    model = ComposeChat(*searches, ["cut"], [], ["Written again."])
    events = await run_chat(ws, svc, model, settings=compose_with())
    assert _text(events) == "Written again."
    assert [m["content"] for m in model.calls[-1]["messages"]].count(WRAP_UP) == 1


@pytest.mark.parametrize("value", ["off", "none", ""])
async def test_compose_can_be_switched_off(ws, svc, value):
    model = ComposeChat([call("search", queries=["bids"])], ["the draft"])
    events = await run_chat(ws, svc, model, settings=compose_with(value))
    assert len(model.calls) == 2 and all(c["effort"] is None for c in model.calls)
    assert _text(events) == "the draft"


async def test_no_compose_without_a_tool_round(ws, svc):
    model = ComposeChat(["Hello ", "there."])
    events = await run_chat(ws, svc, model, settings=compose_with())
    assert types(events) == ["text", "text", "done"] and len(model.calls) == 1


async def test_compose_effort_is_read_from_the_environment(ws, svc):
    model = ComposeChat([call("search", queries=["bids"])], ["draft"], ["final"])
    await run_chat(ws, svc, model, settings=compose_with("medium"))
    assert model.calls[2]["effort"] == "medium"


def test_set_value_is_refused_when_the_customer_did_not_say_which_value():
    values = [{"key": "warehouse-module.users", "value": "40"}, {"key": "payroll-module.users", "value": "100"},
              {"key": "contract.term", "value": "3 years"}]
    assert [v["key"] for v in ambiguous_key(values, "warehouse-module.users", "Update the user count to 75.")] == [
        "warehouse-module.users", "payroll-module.users"]
    assert ambiguous_key(values, "warehouse-module.users", "We now have 75 warehouse users.") == []  # named
    assert ambiguous_key(values, "warehouse-module.users", "The 40 is out of date, make it 75.") == []  # named by its figure
    assert ambiguous_key(values, "contract.term", "Make it 5 years.") == []  # the only value of its kind
    many = [{"key": "meter-to-cash-module.users", "value": "40"}, {"key": "hr-core.users", "value": "100"}]
    assert ambiguous_key(many, "meter-to-cash-module.users", "Update the user count to 75.")  # "to" names nothing


async def test_missing_key_gives_error_event_and_still_done(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat(ModelUnavailable("OPENAI_API_KEY is not set")), "hi")
    assert events == [{"type": "error", "message": "OPENAI_API_KEY is not set"}, {"type": "done", "message": events[-1]["message"]}]
    assert [m["role"] for m in ChatStore(ws.bid).messages()] == ["user", "assistant"]


async def test_the_cache_key_is_one_for_the_bid_and_sent_on_every_call(ws, svc):
    model = ScriptedChat([call("search", query="bids")], ["done"])
    await run_chat(ws, svc, model, "q")
    keys = {c.cache_key for c in model.chat_calls}
    assert keys == {cache_key(ws.bid.folder)} and next(iter(keys)).startswith("fxchat-")


async def test_the_last_round_has_no_tools_so_the_model_answers(ws, svc):
    class Greedy(ScriptedChat):
        async def stream(self, messages, tools, *, cache_key=None, allow_tools=True, effort=None):
            self.turns = [[call("search", query="bids")] if allow_tools else ["Here is what I found."]]
            async for item in super().stream(messages, tools, cache_key=cache_key, allow_tools=allow_tools, effort=effort):
                yield item

    model = Greedy()
    events = await run_chat(ws, svc, model)
    # the tool list is sent on every call, the same one; the last call may not use it
    assert [c.allow_tools for c in model.chat_calls] == [True] * MAX_ROUNDS + [False]
    assert len({len(c.tools) for c in model.chat_calls}) == 1 and len(model.chat_calls[0].tools) == len(TOOL_SPECS)
    assert sum(1 for e in events if e["type"] == "tool") == MAX_ROUNDS
    # every round used its tools: the rounds ran out, and the error says so beside the answer written with the tools off
    assert types(events)[-2:] == ["error", "done"] and events[-2]["message"] == f"Stopped after {MAX_ROUNDS} rounds of tool calls."
    assert events[-1]["message"]["text"] == "Here is what I found."


async def test_about_lists_names_and_finds_every_fact_naming_one(tmp_path):
    facts = [dict(f) for f in MORE]
    facts[0]["mentions"] = ["Jane Roe"]
    facts[4]["mentions"] = ["Roe", "Help Desk"]
    ctx = ctx_of(make_ledger(tmp_path, facts), summaries())
    about = BY_NAME["about"].run
    listed = await about(ctx, {})
    assert [n["name"] for n in listed["names"]] == ["Jane Roe", "Help Desk"]
    got = await about(ctx, {"name": "jane"})
    assert [r["fact_id"] for r in got["facts"]] == ["f_b1", "f_r1"]
    again = await about(ctx, {"name": "Roe"})
    assert again["facts"][0] == {"fact_id": "f_b1", "sent_before": True}
    assert "note" in (await about(ctx, {"name": "nobody"}))


# --- get_fact brings the other facts of its section (DECISIONS 9.30) ---------------------------------------------------

def _section_bid(tmp_path, n=4):
    from ledger_kit import cite, fact
    head = fact("f_all", "X", "Proposals must meet all mandatory requirements", [cite("p7.1", 7, "Meet all of them.", "4.2 Musts")])
    items = [fact(f"f_m{i}", "G", f"Requirement {i}", [cite(f"p7.{i + 1}", 7, f"M-{i}.", "4.2 Musts")]) for i in range(1, n + 1)]
    other = fact("f_far", "D", "Bids due March 3", [cite("p9.1", 9, "Due March 3.", "5 Schedule")])
    return make_ledger(tmp_path, [head, *items, other])


async def test_get_fact_gives_the_rest_of_its_section(tmp_path, svc):
    ctx = ctx_of(_section_bid(tmp_path), svc)
    one = await use(ctx, "get_fact", fact_id="f_all")
    near = one["same_section"]
    assert near["title"] == "4.2 Musts" and "more" not in near
    assert [i["fact_id"] for i in near["items"]] == ["f_m1", "f_m2", "f_m3", "f_m4"]  # document order, not the fact read
    assert near["items"][0] == {"fact_id": "f_m1", "category": "G", "text": "Requirement 1"}
    many = await use(ctx, "get_fact", fact_ids=["f_all", "f_m2", "f_far"])
    assert [s["title"] for s in many["same_section"]] == ["4.2 Musts"]  # one entry per section; a section alone gives none
    assert [i["fact_id"] for i in many["same_section"][0]["items"]] == ["f_m1", "f_m3", "f_m4"]  # the facts read are left out


async def test_a_long_section_gives_the_nearest_facts_and_counts_the_rest(tmp_path, svc):
    from fact_extractor.chat.tools_read import MAX_SECTION_FACTS
    ctx = ctx_of(_section_bid(tmp_path, MAX_SECTION_FACTS + 5), svc)
    near = (await use(ctx, "get_fact", fact_id="f_m9"))["same_section"]
    ids = [i["fact_id"] for i in near["items"]]
    assert len(ids) == MAX_SECTION_FACTS and near["more"] == 5
    assert "f_m8" in ids and "f_m10" in ids and "f_m17" not in ids  # nearest to the fact read, in document order
    assert ids == sorted(ids, key=lambda i: 0 if i == "f_all" else int(i[3:]))
