"""`ask_customer`: the chat ends its turn with a card of choices, and a click on one comes back (DECISIONS 9.40).
Every check has its own error; code writes every label; an Ambiguous refusal always ends in a card. No model is called."""

import json

import pytest
from chatkit import JSON_PLAN, NO_COMPOSE, ScriptedChat, call, ctx_of, events_of, planning, run_chat, summaries, use
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat import Agent, ChatStore, chat
from fact_extractor.chat.ask import SAFETY_QUESTION, Choice, cut, find_choice
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.tools import run_tool
from fact_extractor.chat.turn import Stage, Turn
from fact_extractor.ledger import BadRequest
from fact_extractor.settings import Settings

DATES = [("selection.date", "2027-01-15", "Selection", "Selection is on 2027-01-15."),
         ("go-live.date", "2027-03-01", "Dates, 1. Introduction", "Go-live is on 1 March 2027."),
         ("migration.date", "2027-02-01", "Migration", "Data migration finishes 2027-02-01."),
         ("demo.date", "2027-01-20", "Shortlist", "The shortlist demonstrations run on 2027-01-20.")]
FOUR = [k for k, *_ in DATES]
ASK = dict(question="Which of these dates do you mean?", kind="value", options=FOUR)


def keyed(fid, key, value, section, text):
    return {**fact(fid, "D", text, [cite(fid, 1, text, section)]), "key": key, "value": value, "level": 1, "doc_id": "doc"}


FACTS = [*(keyed(f"f_k{i}", *row) for i, row in enumerate(DATES)),
         keyed("f_t1", "contract.term", "3 years", "Term", "The contract runs for 3 years."),
         fact("f_n1", "R", "Vendor must keep 24/7 support " + "and answer within the hour " * 6, [cite("p3.1", 3, "Support.", "Support")]),
         fact("f_n2", "R", "Vendor must train staff", [cite("p3.2", 3, "Training.")])]


@pytest.fixture
def ledger(tmp_path):
    return make_ledger(tmp_path, FACTS)


def ctx_for(ledger, said="Move the date to January 2."):
    ctx = ctx_of(ledger, summaries())
    ctx.said = said
    return ctx


async def refused(ctx, **kw):
    with pytest.raises(ToolError) as e:
        await use(ctx, "ask_customer", **{**ASK, **kw})
    return str(e.value)


# --- the checks, each with its own error -------------------------------------------------------------------------


async def test_a_call_that_does_not_fit_the_arguments_is_refused_by_name(ledger):
    ctx = ctx_for(ledger)
    with pytest.raises(ToolError, match=r"bad arguments: kind: required; value: the options are keys"):
        await use(ctx, "ask_customer", question=ASK["question"], options=FOUR)
    with pytest.raises(ToolError, match=r"unknown argument label; the arguments are: question, kind, options"):
        await use(ctx, "ask_customer", **ASK, label="x")


async def test_1_a_kind_that_is_not_value_or_fact(ledger):
    assert await refused(ctx_for(ledger), kind="date") == 'kind must be "value" (keys of keyed values) or "fact" (fact IDs); got "date"'


@pytest.mark.parametrize("options, error", [
    (["go-live.date"], "options: give 2 to 12 IDs to choose between, not 1; with one option, there is nothing to ask: go on with it"),
    ([], "options: give 2 to 12 IDs to choose between, not 0; with none, there is nothing to ask"),
    ([f"k{i}.date" for i in range(13)], "options: give 2 to 12 IDs to choose between, not 13; keep the 12 most likely"),
])
async def test_2_too_few_or_too_many_options(ledger, options, error):
    assert await refused(ctx_for(ledger), options=options) == error


async def test_3_an_option_given_twice(ledger):
    assert await refused(ctx_for(ledger), options=["go-live.date", "demo.date", "go-live.date"]) == (
        "options: go-live.date is given twice; every option must be different")


async def test_4_unknown_keys_and_facts_are_all_named(ledger):
    ctx = ctx_for(ledger)
    assert await refused(ctx, options=["golive.date", "demo.date", "launch.date"]) == (
        "options: no value has the keys golive.date, launch.date; use keys exactly as get_values or the set_value refusal gives "
        "them, for example contract.term")
    assert await refused(ctx, kind="fact", options=["f_n1", "f_zzz"]) == (
        "options: no fact f_zzz; use fact IDs that search, get_fact or about returned")
    assert (await refused(ctx, kind="fact", options=["f_n1", "f_zzz", "f_yyy"])).startswith("options: no facts f_zzz, f_yyy; ")
    assert await refused(ctx, options=["Go-Live.date", "demo.date"]) == (  # a key is given as it is stored: nothing is lowercased
        "options: no value has the key Go-Live.date; use keys exactly as get_values or the set_value refusal gives them, "
        "for example contract.term")


async def test_5_a_fact_id_under_value_and_a_key_under_fact(ledger):
    ctx = ctx_for(ledger)
    assert await refused(ctx, options=["f_n1", "demo.date"]) == (
        'options: f_n1 is a fact ID, but kind is "value"; give keys, or set kind to "fact"')
    assert await refused(ctx, kind="fact", options=["f_n1", "demo.date", "contract.term"]) == (
        'options: demo.date, contract.term are value keys, but kind is "fact"; give fact IDs, or set kind to "value"')


async def test_6_every_key_the_set_value_refusal_listed_must_be_offered(ledger):
    ctx = ctx_for(ledger)
    with pytest.raises(ToolError, match="Ambiguous"):
        await use(ctx, "set_value", key="go-live.date", value="2027-01-02", kind="update")
    assert ctx.ambiguous_keys == sorted(FOUR)  # as the refusal lists them
    assert await refused(ctx, options=["go-live.date", "demo.date", "selection.date"]) == (
        "options: the set_value refusal listed 4 keys; migration.date is missing. Give every key it listed")
    assert await refused(ctx, options=["go-live.date", "demo.date"]) == (
        "options: the set_value refusal listed 4 keys; migration.date, selection.date are missing. Give every key it listed")
    await use(ctx, "ask_customer", **ASK)  # all four: accepted


@pytest.mark.parametrize("question, error", [
    ("Which?", "question: it is 6 characters; give 10 to 200, one short question"),
    ("Which date do you mean? " + "x" * 200 + "?", "question: it is 225 characters; give 10 to 200, one short question"),
    ("Which of these dates do you mean", 'question: must end with "?"; ask one question the buttons answer, for example "Which date do you mean?"'),
    ("Which date do you mean? ", "question: must not start or end with spaces; send the question alone"),
    ("Which date, [[source:f_k1]], do you mean?", "question: must not contain a [[...]] marker; write plain words, the card shows the options"),
    ("Is it go-live.date or demo.date?", 'question: must not name the option go-live.date; the card shows every option, so ask without '
                                          'listing them, for example "Which date did you mean?"'),
])
async def test_7_the_question_has_its_own_rules(ledger, question, error):
    assert await refused(ctx_for(ledger), question=question) == error


async def test_7_a_fact_ID_in_the_question_is_refused_too(ledger):
    assert (await refused(ctx_for(ledger), kind="fact", question="Do you mean f_n1 or the other one?", options=["f_n1", "f_n2"])
            ).startswith("question: must not name the option f_n1;")


async def test_8_called_with_other_tools_in_the_round(ledger):
    ctx = ctx_for(ledger)
    ctx.other_calls = 1
    assert await refused(ctx) == "call ask_customer alone, after the other tools of this turn have returned"
    assert ctx.asked is None


async def test_9_a_second_call_in_the_turn(ledger):
    ctx = ctx_for(ledger)
    await use(ctx, "ask_customer", **ASK)
    assert await refused(ctx) == "you already asked the customer this turn; end your answer"


async def test_10_while_exploring_and_in_the_last_round_before_the_plan_it_works(ledger):
    for exploring, proposing in ((True, False), (True, True)):
        ctx = ctx_for(ledger)
        ctx.exploring, ctx.proposing = exploring, proposing
        run = await run_tool(ctx, call("ask_customer", **ASK))
        assert run.event["ok"] and ctx.asked is not None and ctx.asked["question"] == ASK["question"]
    ctx = ctx_for(ledger)
    ctx.exploring, ctx.proposing = True, True
    assert "No more lookups" in (await run_tool(ctx, call("get_values", keys=["go-live.date"]))).result["error"]


# --- the labels are written by code -------------------------------------------------------------------------------


async def test_a_value_option_says_its_key_in_words_its_value_and_where_it_is_read_from(ledger):
    ctx = ctx_for(ledger)
    assert await use(ctx, "ask_customer", **ASK) == {
        "ok": True, "asked": True, "note": "The customer sees the question and the choices. Write nothing more; your turn ends."}
    card = ctx.asked
    assert card["ask_id"].startswith("a_") and (card["question"], card["kind"]) == (ASK["question"], "value")
    assert card["options"][1] == {"id": "go-live.date", "label": "Go live date: 2027-03-01 (Dates, 1. Introduction)",
                                  "detail": "Go-live is on 1 March 2027."}
    assert [o["id"] for o in card["options"]] == FOUR  # in the order the model gave them


async def test_a_fact_option_is_its_text_cut_to_120_characters_with_its_section_as_the_detail(ledger):
    ctx = ctx_for(ledger)
    await use(ctx, "ask_customer", question="Which of these did you mean?", kind="fact", options=["f_n1", "f_n2"])
    long, short = ctx.asked["options"]
    assert len(long["label"]) == 120 and long["label"].endswith("…") and long["detail"] == "Support"
    assert short == {"id": "f_n2", "label": "Vendor must train staff", "detail": "S"}
    assert cut("a  b\nc", 5) == "a b c" and cut("abcdef", 5) == "abcd…"


# --- the turn: the loop stops, the reply is the question, the ask is stored --------------------------------------


def moves_the_date():
    return ScriptedChat([call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")],
                        [call("ask_customer", "c2", **ASK)])


async def test_the_card_ends_the_turn_with_no_more_rounds_and_no_compose(ledger):
    model = moves_the_date()
    events = await run_chat(ledger, summaries(), model, "Move the date to January 2.", settings=Settings(compose_effort="low"))
    assert len(model.chat_calls) == 2 and not any(c.effort for c in model.chat_calls)  # no third round, no compose call
    assert [e["type"] for e in events] == ["tool", "tool", "text", "done"]
    assert events[2]["delta"] == ASK["question"]
    done = events[-1]["message"]
    assert done["text"] == ASK["question"] and done["tools"][1]["ok"] is True
    assert [o["id"] for o in done["ask"]["options"]] == FOUR and done["ask"]["kind"] == "value"
    assert ledger.log() == []  # nothing was changed
    assert ChatStore(ledger.bid).messages()[-1]["ask"] == done["ask"]


async def test_the_asked_status_is_stored_even_with_no_planning(ledger):
    events = await run_chat(ledger, summaries(), moves_the_date(), "Move the date to January 2.")
    assert events[-1]["message"]["planning"]["status"] == "asked"
    assert events[-1]["message"]["planning"]["question"] == ASK["question"]


async def test_a_text_before_the_card_stays_and_the_question_follows_it(ledger):
    model = ScriptedChat([call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")],
                         ["Four dates fit. ", call("ask_customer", "c2", **ASK)])
    events = await run_chat(ledger, summaries(), model, "Move the date to January 2.")
    assert events[-1]["message"]["text"] == "Four dates fit. \n\n" + ASK["question"]


async def test_other_tools_in_the_round_refuse_the_card_and_the_next_round_may_ask_alone(ledger):
    model = ScriptedChat([call("get_values", "c1", keys=["go-live.date"]), call("ask_customer", "c2", **ASK)],
                         [call("set_value", "c3", key="go-live.date", value="2027-01-02", kind="update")],
                         [call("ask_customer", "c4", **ASK)])
    events = await run_chat(ledger, summaries(), model, "Move the date to January 2.")
    tools = events[-1]["message"]["tools"]
    assert [(t["name"], t["ok"]) for t in tools] == [("get_values", True), ("ask_customer", False), ("set_value", False), ("ask_customer", True)]
    assert "call ask_customer alone" in tools[1]["summary"] and events[-1]["message"]["ask"]["kind"] == "value"


async def test_a_card_called_while_a_plan_runs_ends_the_turn_and_the_answer_is_routed_as_the_reply(ledger):
    model = ScriptedChat([JSON_PLAN], [call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")], [call("ask_customer", "c2", **ASK)])
    turn = Turn(Agent(ledger, summaries(), model, planning("never"), None, NO_COMPOSE), "Move the date to January 2.")
    events = [e async for e in turn.events()]
    assert turn.trace == [Stage.START, Stage.EXPLORE, Stage.SHOW, Stage.RUN, Stage.FINISH, Stage.DONE]
    done = events[-1]["message"]
    assert done["planning"]["status"] == "asked" and done["ask"]["question"] == ASK["question"]
    assert done["text"].endswith(ASK["question"])


# --- the safety net: an ambiguity always ends in a card ------------------------------------------------------------


async def test_prose_after_an_ambiguous_refusal_is_replaced_by_a_card_code_builds(ledger):
    model = ScriptedChat([call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")],
                         ["Which date do you mean: the go-live, the migration or the selection date?"])
    events = await run_chat(ledger, summaries(), model, "Move the date to January 2.")
    done = events[-1]["message"]
    assert done["text"] == SAFETY_QUESTION == "Which value did you mean to change?"
    assert sorted(o["id"] for o in done["ask"]["options"]) == sorted(FOUR) and done["ask"]["kind"] == "value"
    assert done["planning"]["status"] == "asked" and ledger.log() == []
    assert [e["ask"] for e in events_of(ledger) if e["event"] == "assistant_message"] == ["by code"]


async def test_calls_that_kept_failing_end_in_the_same_card(ledger):
    model = ScriptedChat([call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")],
                         [call("ask_customer", "c2", **{**ASK, "options": ["go-live.date", "demo.date"]})], ["Sorry."])
    events = await run_chat(ledger, summaries(), model, "Move the date to January 2.")
    assert events[-1]["message"]["text"] == SAFETY_QUESTION and len(events[-1]["message"]["ask"]["options"]) == 4


async def test_a_card_the_model_asked_is_logged_as_asked_by_the_tool(ledger):
    await run_chat(ledger, summaries(), moves_the_date(), "Move the date to January 2.")
    assert [e["ask"] for e in events_of(ledger) if e["event"] == "assistant_message"] == ["by tool"]


async def test_no_card_without_an_ambiguous_refusal(ledger):
    events = await run_chat(ledger, summaries(), ScriptedChat(["Fine."]), "hi")
    assert "ask" not in events[-1]["message"] and "ask" not in [e for e in events_of(ledger) if e["event"] == "assistant_message"][0]


# --- the answer comes back: the click ------------------------------------------------------------------------------


async def test_a_picked_key_is_named_so_set_value_goes_through_for_it_alone(ledger):
    ctx = ctx_for(ledger, "That one.")
    with pytest.raises(ToolError, match="Ambiguous"):
        await use(ctx, "set_value", key="go-live.date", value="2027-01-02", kind="update")
    ctx.chosen.add("go-live.date")
    assert (await use(ctx, "set_value", key="go-live.date", value="2027-01-02", kind="update"))["new"] == "2027-01-02"
    with pytest.raises(ToolError, match="Ambiguous"):  # a sibling is still checked as before
        await use(ctx, "set_value", key="migration.date", value="2027-01-02", kind="update")


async def asked_once(ledger, **kw):
    await run_chat(ledger, summaries(), moves_the_date(), "Move the date to January 2.", **kw)
    return ChatStore(ledger.bid).messages()[-1]["ask"]


async def test_the_next_turn_is_told_what_was_picked_and_may_set_the_picked_value(ledger):
    card = await asked_once(ledger)
    model = ScriptedChat([call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")], ["Done."])
    picked = Choice(card["ask_id"], "go-live.date")
    events = [e async for e in chat(Agent(ledger, summaries(), model, None, None, NO_COMPOSE), "That one.", picked)]
    first = model.seen[0]
    assert first[-1]["role"] == "system" and first[-1]["content"].startswith(
        "The customer picked: go-live.date (Go live date: 2027-03-01 (Dates, 1. Introduction))\n")
    assert events[-1]["message"]["tools"][0]["ok"] is True and ledger.state().value("go-live.date")["value"] == "2027-01-02"
    assert ledger.state().value("migration.date")["value"] == "2027-02-01"  # nothing else changed
    assert [e["option"] for e in events_of(ledger) if e["event"] == "choice"] == ["go-live.date"]


async def test_a_typed_answer_is_handled_as_before(ledger):
    await asked_once(ledger)
    model = ScriptedChat([call("set_value", "c1", key="go-live.date", value="2027-01-02", kind="update")], ["Which one?"])
    await run_chat(ledger, summaries(), model, "That one.")
    assert not any("The customer picked" in json.dumps(m) for m in model.seen[0])


async def test_find_choice_names_what_is_wrong(ledger):
    card = await asked_once(ledger)
    stored = ChatStore(ledger.bid).messages()
    ask, option = find_choice(stored, Choice(card["ask_id"], "demo.date"))
    assert ask["ask_id"] == card["ask_id"] and option["id"] == "demo.date"
    with pytest.raises(BadRequest, match=f"choice.ask_id: no question a_nope is waiting; the question waiting is {card['ask_id']}"):
        find_choice(stored, Choice("a_nope", "demo.date"))
    with pytest.raises(BadRequest, match=r"choice.option: f_n1 is not an option of question a_\w+; the options are: selection.date, go-live"):
        find_choice(stored, Choice(card["ask_id"], "f_n1"))
    with pytest.raises(BadRequest, match="the last reply asked nothing with choices"):
        find_choice([{"role": "assistant", "text": "hi"}], Choice("a_1", "x"))
    with pytest.raises(BadRequest, match="the last reply asked nothing with choices"):
        find_choice([], Choice("a_1", "x"))
    with pytest.raises(BadRequest, match="the last reply asked nothing with choices"):
        find_choice([*stored, {"role": "user", "text": "typed"}], Choice(card["ask_id"], "demo.date"))


# --- while exploring: the card replaces the plan (DECISIONS 9.40, 2026-12-05) ---------------------------------------

CALDERA = [*FACTS, keyed("f_k9", "proposal.due", "2026-12-18", "Schedule", "Proposals are due on 2026-12-18.")]
MOVED = "The buyer moved the date to January 2."
GUESS = "You mean January 2, 2027, for the proposal due date (proposal.due), rather than another deadline."
CONFUSABLE = ["proposal.due", "demo.date", "go-live.date", "migration.date", "selection.date"]  # the guessed key first, then the date keys


@pytest.fixture
def caldera(tmp_path):
    return make_ledger(tmp_path, CALDERA)


def plan_guessing(**kw):
    return dict(steps=["Set the proposal due value to January 2, 2027", "Answer"], assumed=GUESS, **kw)


async def explore_turn(ledger, model, message=MOVED):
    turn = Turn(Agent(ledger, summaries(), model, planning("never"), None, NO_COMPOSE), message)
    return turn, [e async for e in turn.events()]


async def test_ask_customer_while_exploring_ends_the_turn_with_the_card_and_no_plan(caldera):
    model = ScriptedChat([call("get_values", "c1", keys=["proposal.due"])], [call("ask_customer", "c2", **ASK)])
    turn, events = await explore_turn(caldera, model)
    assert turn.trace == [Stage.START, Stage.EXPLORE, Stage.ASK, Stage.FINISH, Stage.DONE]
    done = events[-1]["message"]
    assert len(model.chat_calls) == 2  # no more lookup rounds, no JSON plan call, no run
    assert done["text"] == ASK["question"] and [o["id"] for o in done["ask"]["options"]] == FOUR
    assert done["planning"]["status"] == "asked" and done["planning"]["question"] == ASK["question"]
    assert "steps" not in done["planning"] and caldera.log() == []
    assert [e["ask"] for e in events_of(caldera) if e["event"] == "assistant_message"] == ["by tool"]


async def test_while_exploring_the_card_is_refused_with_other_calls_in_the_round_and_asked_alone_in_the_next(caldera):
    model = ScriptedChat([call("get_values", "c1", keys=["proposal.due"]), call("ask_customer", "c2", **ASK)],
                         [call("ask_customer", "c3", **ASK)])
    _, events = await explore_turn(caldera, model)
    tools = events[-1]["message"]["tools"]
    assert [(t["name"], t["ok"]) for t in tools] == [("get_values", True), ("ask_customer", False), ("ask_customer", True)]
    assert "call ask_customer alone" in tools[1]["summary"]


async def test_a_plan_that_guesses_which_value_is_refused_and_the_keys_are_kept(caldera):
    ctx = ctx_for(caldera, MOVED)
    ctx.exploring = True
    with pytest.raises(ToolError) as e:
        await use(ctx, "propose_plan", **plan_guessing())
    assert str(e.value) == (
        "assumed: you are guessing which value the customer means (proposal.due); their message does not name it. Do not assume it: "
        "call ask_customer with kind \"value\" and every key they could mean: " + ", ".join(CONFUSABLE))
    assert ctx.ambiguous_keys == CONFUSABLE and ctx.proposed is None
    assert await refused(ctx, options=["proposal.due", "go-live.date"]) == (
        "options: the set_value refusal listed 5 keys; demo.date, migration.date, selection.date are missing. Give every key it listed")
    await use(ctx, "ask_customer", question=ASK["question"], kind="value", options=CONFUSABLE)


async def test_a_key_the_customer_named_or_picked_is_not_a_guess(caldera):
    ctx = ctx_for(caldera, "Move the proposal due date to January 2.")
    ctx.exploring = True
    await use(ctx, "propose_plan", **plan_guessing())
    ctx = ctx_for(caldera, MOVED)
    ctx.exploring, ctx.chosen = True, {"proposal.due"}
    await use(ctx, "propose_plan", **plan_guessing())
    ctx = ctx_for(caldera, "The buyer moved the proposal deadline from 2026-12-18 to January 2.")  # its figure, not its words
    ctx.exploring = True
    await use(ctx, "propose_plan", **plan_guessing())


async def test_an_assumption_that_names_no_key_or_a_key_with_nothing_to_confuse_it_with_is_not_refused(caldera):
    ctx = ctx_for(caldera, MOVED)
    ctx.exploring = True
    await use(ctx, "propose_plan", steps=["Set the date", "Answer"], assumed="You mean the go-live date, not another deadline.")
    ctx = ctx_for(caldera, "The term is now 5 years.")
    ctx.exploring = True
    await use(ctx, "propose_plan", steps=["Set the term", "Answer"], assumed="You mean contract.term, not the notice period.")
    ctx = ctx_for(caldera, MOVED)
    ctx.exploring = True
    await use(ctx, "propose_plan", steps=["Set proposal.due", "Answer"])  # no assumed: set_value's own check guards the write


async def test_after_the_refusal_the_model_may_ask_and_the_turn_ends_with_the_card(caldera):
    model = ScriptedChat([call("propose_plan", "c1", **plan_guessing())],
                         [call("ask_customer", "c2", question=ASK["question"], kind="value", options=CONFUSABLE)])
    turn, events = await explore_turn(caldera, model)
    assert turn.trace == [Stage.START, Stage.EXPLORE, Stage.ASK, Stage.FINISH, Stage.DONE]
    done = events[-1]["message"]
    assert [o["id"] for o in done["ask"]["options"]] == CONFUSABLE and done["planning"]["status"] == "asked"
    assert [(t["name"], t["ok"]) for t in done["tools"]] == [("propose_plan", False), ("ask_customer", True)]
    assert "you are guessing which value" in done["tools"][0]["summary"]


async def test_the_safety_card_applies_when_the_model_writes_prose_after_the_refusal(caldera):
    model = ScriptedChat([call("propose_plan", "c1", **plan_guessing())], ["Which deadline do you mean?"], ["Which deadline do you mean?"],
                         ["Which deadline do you mean?"])
    _, events = await explore_turn(caldera, model)
    done = events[-1]["message"]
    assert done["text"] == SAFETY_QUESTION and sorted(o["id"] for o in done["ask"]["options"]) == sorted(CONFUSABLE)
    assert done["planning"]["status"] == "asked" and caldera.log() == []
    assert [e["ask"] for e in events_of(caldera) if e["event"] == "assistant_message"] == ["by code"]


@pytest.mark.parametrize("where", ["text", "json"])
async def test_a_plan_written_as_text_that_guesses_is_not_shown_the_safety_card_is(caldera, where):
    plan = json.dumps({"steps": ["Set the proposal due value to January 2, 2027", "Answer"], "assumed": GUESS, "findings": "x"})
    model = ScriptedChat([plan]) if where == "text" else ScriptedChat(["I am not sure."], [plan])  # in the lookup round, or the JSON call
    turn, events = await explore_turn(caldera, model)
    assert turn.trace == [Stage.START, Stage.EXPLORE, Stage.ASK, Stage.FINISH, Stage.DONE]
    done = events[-1]["message"]
    assert done["text"] == SAFETY_QUESTION and sorted(o["id"] for o in done["ask"]["options"]) == sorted(CONFUSABLE)
    assert done["planning"]["status"] == "asked" and "Set the proposal" not in json.dumps(done["planning"])
    assert caldera.log() == []


async def test_a_plan_written_as_text_that_names_what_the_customer_named_is_kept(caldera):
    plan = json.dumps({"steps": ["Read proposal.due", "Answer"], "assumed": GUESS})
    turn, events = await explore_turn(caldera, ScriptedChat([plan], ["Done."]), "Move the proposal due date to January 2.")
    assert Stage.ASK not in turn.trace and "ask" not in events[-1]["message"]
