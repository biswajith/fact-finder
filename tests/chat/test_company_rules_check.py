"""`check_company_rules` in a bid's chat: the check of the Conflicts page's "Check again", from the chat. A scripted model; no key."""

import re
import sys
from pathlib import Path

import pytest
from chatkit import ctx_of, use
from conftest import ScriptedClient, task_name
from ledger_kit import cite, fact, make_bid
from rulekit import add_rules, bid_with_cards, card_conflicts, card_facts

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "harbor"))
import harbor  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.chat.errors import ToolError  # noqa: E402
from fact_extractor.chat.guards import RULES_CHECK_NOT_LISTED, unmade  # noqa: E402
from fact_extractor.chat.plan import RULES_CHECK_ID, Change, why_ask  # noqa: E402
from fact_extractor.chat.tools_plan import plan_changes  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402
from fact_extractor.chat.planprompts import EXPLORE_REFUSED  # noqa: E402
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, run_tool  # noqa: E402
from fact_extractor.company import RuleBook  # noqa: E402
from fact_extractor.ledger import Ledger  # noqa: E402
from fact_extractor.llm import Scripted  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402
from chatkit import call  # noqa: E402


def policy_model(req):
    """Says the statement that mentions a contract term breaks every rule."""
    if task_name(req) != "POLICY":
        return "END|0\n"
    n = next(m.group(1) for m in re.finditer(r"^S(\d+)\|.*contract term", req.task, re.M))
    return f"S{n}|C1|contracts of five years|contracts of two years\nEND|1\n"


@pytest.fixture
def ctx(tmp_path):
    harbor.install(tmp_path)
    bid = Bid(Layout(tmp_path), harbor.BID)
    build(bid)
    RuleBook(Layout(tmp_path)).add(name="Contract length", words="Contracts run at most two years.", approver="CFO", no_exceptions=False)
    c = ctx_of(Ledger(bid), ModelHolder(Scripted()))
    c.small = lambda: ScriptedClient(policy_model)
    return c


def policy_file(ctx):
    return ctx.ledger.bid.paths.policy


async def test_it_checks_stores_the_answer_and_gives_the_open_conflicts(ctx):
    got = await use(ctx, "check_company_rules")
    assert got["asked"] is True and got["stale_before"] is True and got["company_rule_conflicts"] == 1
    [card] = got["open"]
    assert card["rule"] == "r1" and card["approver"] == "CFO" and card["title"] and "no_exceptions" not in card
    assert policy_file(ctx).exists()
    assert [c["id"] for c in ctx.ledger.state().conflicts if c.get("origin") == "policy"] == [card["conflict_id"]]
    assert ctx.conflict_ids == [card["conflict_id"]]  # shown as a card under the reply


async def test_the_stored_answer_is_reused_when_nothing_changed(ctx):
    await use(ctx, "check_company_rules")
    again = await use(ctx, "check_company_rules")
    assert again["asked"] is False and again["stale_before"] is False and again["company_rule_conflicts"] == 1


async def test_get_company_rules_says_whether_the_check_is_out_of_date(ctx):
    assert (await use(ctx, "get_company_rules"))["checked_against_current_rules"] is False
    await use(ctx, "check_company_rules")
    assert (await use(ctx, "get_company_rules"))["checked_against_current_rules"] is True


@pytest.mark.parametrize("small", [None, lambda: None])
async def test_with_no_model_key_it_is_refused_and_writes_nothing(ctx, small):
    ctx.small = small
    with pytest.raises(ToolError, match="No model key is set, so the company rules can't be checked"):
        await use(ctx, "check_company_rules")
    assert not policy_file(ctx).exists()


async def test_it_is_refused_while_exploring_and_writes_nothing(ctx):
    ctx.exploring = True
    run = await run_tool(ctx, call("check_company_rules"))
    assert run.result == {"error": EXPLORE_REFUSED} and not run.changed and not policy_file(ctx).exists()


async def test_it_runs_in_an_approved_plan_that_lists_it(ctx):
    ctx.plan, ctx.plan_changes = [], {RULES_CHECK_ID}
    run = await run_tool(ctx, call("check_company_rules"))
    assert run.event["ok"] is True and run.changed and run.result["company_rule_conflicts"] == 1


@pytest.mark.parametrize("listed", [set(), {"f_1"}])
async def test_it_is_refused_in_a_plan_that_does_not_list_it_and_writes_nothing(ctx, listed):
    ctx.plan, ctx.plan_changes = [], listed
    run = await run_tool(ctx, call("check_company_rules"))
    assert run.result == {"error": RULES_CHECK_NOT_LISTED} and not run.changed and not policy_file(ctx).exists()


def test_a_plan_that_lists_the_check_waits_under_risky_and_not_under_never():
    listed = [Change("rules_check", RULES_CHECK_ID)]
    assert why_ask("risky", listed, kind="do") == "a check of the company rules costs model calls"
    assert why_ask("risky", [], kind="do") == "" and why_ask("never", listed, kind="do") == ""


async def test_a_plan_lists_the_check_with_its_fixed_id_and_no_other(ctx):
    assert plan_changes(ctx, [{"op": "rules_check", "id": RULES_CHECK_ID}]) == [Change("rules_check", RULES_CHECK_ID)]
    with pytest.raises(ToolError, match="rules_check change has the id company-rules"):
        plan_changes(ctx, [{"op": "rules_check", "id": "r1"}])
    assert plan_changes(ctx, [{"op": "rules_check", "id": "r1"}], strict=False) == []


def test_a_listed_check_is_not_an_unmade_change_for_the_loop(ctx):
    ctx.plan, ctx.plan_changes = [], {RULES_CHECK_ID}
    assert unmade(ctx) == []


def test_it_makes_the_interface_reload_what_a_write_does_and_is_not_a_lookup():
    assert BY_NAME["check_company_rules"].changes == ("facts", "conflicts", "summaries") and "check_company_rules" not in READ_TOOLS


async def test_it_takes_no_arguments(ctx):
    with pytest.raises(ToolError):
        await use(ctx, "check_company_rules", force=True)
    assert not policy_file(ctx).exists()


async def test_a_company_rule_conflict_cannot_be_resolved_from_the_chat(tmp_path):
    layout = Layout(tmp_path / "runs")
    add_rules(layout)
    c = ctx_of(Ledger(bid_with_cards(layout)), ModelHolder(Scripted()))
    card = next(x for x in c.ledger.state().conflicts if x.get("origin") == "policy")
    before = len(c.ledger.log())
    for args in ({"option": 0}, {"dismissed": True}, {"text": "fine"}):
        with pytest.raises(ToolError, match="answered only by a person's click on its card"):
            await use(c, "resolve_conflict", conflict_id=card["id"], **args)
    assert len(c.ledger.log()) == before and next(x for x in c.ledger.state().conflicts if x["id"] == card["id"])["status"] == "open"


async def test_an_edit_to_a_fact_in_a_company_rule_conflict_is_refused_every_time_until_the_bid_s_own_is_picked(tmp_path):
    c, card = rule_conflict_ctx(tmp_path)
    fact_id = card["fact_ids"][0]
    c.plan, c.plan_changes = [], {fact_id}  # the guard runs while a plan that lists the fact runs
    text = c.ledger.state().get(fact_id)["text"] + " (reworded)"
    for _ in range(3):
        said = (await run_tool(c, call("edit_fact", fact_id=fact_id, text=text, reason="customer asked"))).result["error"]
        assert "company-rule conflict" in said and card["id"] in said and "Company rules page" in said and "ask_customer" in said
    assert c.rule_asks == {fact_id: card["id"]} and c.ledger.state().get(fact_id)["text"] != text
    c.own_picked.add(fact_id)
    ran = await run_tool(c, call("edit_fact", fact_id=fact_id, text=text, reason="customer asked"))
    assert "error" not in ran.result and c.ledger.state().get(fact_id)["text"] == text


def test_a_headless_turn_gets_the_system_prompt_without_the_skills_rule():
    from fact_extractor.chat.prompt import system_prompt

    plain, full = system_prompt(skills=False), system_prompt()
    assert "\n24. " not in plain and "use_skill" not in plain and "company-rules:" not in plain
    assert full.replace(full[full.index("\n24. "):full.index("\n\nFact categories:")], "") == plain
    assert plain.splitlines()[-1] == "The current counts of facts and open conflicts come in a \"Current state\" message just before each customer message."


def rule_conflict_ctx(tmp_path, *, keyed: bool = False):
    """A bid with the company-rule conflicts; with `keyed`, the first rule's source fact states a value (offer.term = 120) and
    another fact, in no conflict, states offer.ref = A."""
    layout = Layout(tmp_path / "runs")
    book = add_rules(layout)
    facts, conflicts = card_facts(), card_conflicts(book)
    if keyed:
        facts[0] = {**facts[0], "key": "offer.term", "value": "120"}
        facts.append({**fact("f_ref", "C", "Reference A.", [cite("p9.1", 9, "Reference A.")]), "level": 1, "key": "offer.ref", "value": "A"})
    c = ctx_of(Ledger(make_bid(layout.root, facts, conflicts, name="b1", runs=layout.root)), ModelHolder(Scripted()))
    return c, next(x for x in c.ledger.state().conflicts if x.get("origin") == "policy" and x.get("fact_ids"))


def test_a_plan_that_resolves_a_company_rule_conflict_is_refused_when_it_is_proposed(tmp_path):
    c, card = rule_conflict_ctx(tmp_path)
    with pytest.raises(ToolError, match="answered only by a person's click on its card") as e:
        plan_changes(c, [{"op": "resolve", "id": card["id"]}])
    assert card["id"] in str(e.value) and "plan" in str(e.value)
    assert plan_changes(c, [{"op": "resolve", "id": card["id"]}], strict=False) == []


def test_the_plan_refusal_and_the_resolve_refusal_share_one_text(tmp_path):
    from fact_extractor.chat.planprompts import POLICY_CLICK

    c, card = rule_conflict_ctx(tmp_path)
    with pytest.raises(ToolError) as e:
        plan_changes(c, [{"op": "resolve", "id": card["id"]}])
    assert POLICY_CLICK in str(e.value)


async def test_a_set_value_on_a_value_in_a_company_rule_conflict_is_refused_every_time_until_the_bid_s_own_is_picked(tmp_path):
    c, card = rule_conflict_ctx(tmp_path, keyed=True)
    assert "f_r1" in card["fact_ids"] and c.ledger.state().value("offer.term")["fact_ids"] == ["f_r1"]
    args = {"key": "offer.term", "value": "60", "kind": "correction"}
    for reason in ("customer asked", "change the bid's offer term value"):  # a reworded reason is no way round it
        said = (await run_tool(c, call("set_value", reason=reason, **args))).result["error"]
        assert "Company rules page" in said and card["id"] in said and "ask_customer" in said
    assert c.rule_asks == {"offer.term": card["id"]} and c.ledger.state().value("offer.term")["value"] == "120"
    c.own_picked.add("offer.term")
    assert "error" not in (await run_tool(c, call("set_value", reason="x", **args))).result
    assert c.ledger.state().value("offer.term")["value"] == "60"


def set_term():
    from chatkit import call as c_

    return c_("set_value", "c1", key="offer.term", value="60", kind="correction", reason="customer asked")


async def rule_card_turn(tmp_path):
    from chatkit import ScriptedChat, run_chat, summaries

    c, _ = rule_conflict_ctx(tmp_path, keyed=True)
    events = await run_chat(c.ledger, summaries(), ScriptedChat([set_term()], [set_term()], ["I need to know which."]), "Change the rule to 60")
    return c.ledger, events[-1]["message"]


async def test_the_turn_ends_with_a_card_of_our_rule_and_the_bid_s_own(tmp_path):
    ledger, message = await rule_card_turn(tmp_path)
    ask = message["ask"]
    assert [o["id"] for o in ask["options"]] == ["rule:r1", "offer.term"] and ask["kind"] == "value"
    assert ask["options"][0]["label"] == "Our company rule: Price validity" and ask["options"][1]["label"].startswith("The bid's own value: ")
    assert message["text"] == ask["question"] and not [t for t in message["tools"] if t["ok"]]
    assert ledger.state().value("offer.term")["value"] == "120"


async def test_picking_our_rule_keeps_the_change_refused_and_tells_the_model_why(tmp_path):
    from chatkit import NO_COMPOSE, ScriptedChat, summaries

    from fact_extractor.chat import Agent, chat
    from fact_extractor.chat.ask import Choice

    ledger, message = await rule_card_turn(tmp_path)
    model = ScriptedChat([set_term()], ["It is a rule."])
    got = [e async for e in chat(Agent(ledger, summaries(), model, None, None, NO_COMPOSE), "the rule", Choice(message["ask"]["ask_id"], "rule:r1"))]
    assert "Company rules page" in model.seen[0][-1]["content"] and got[-1]["message"]["tools"][0]["ok"] is False
    assert ledger.state().value("offer.term")["value"] == "120"


async def test_picking_the_bid_s_own_value_lets_the_change_run(tmp_path):
    from chatkit import NO_COMPOSE, ScriptedChat, summaries

    from fact_extractor.chat import Agent, chat
    from fact_extractor.chat.ask import Choice

    ledger, message = await rule_card_turn(tmp_path)
    model = ScriptedChat([set_term()], ["Done."])
    got = [e async for e in chat(Agent(ledger, summaries(), model, None, None, NO_COMPOSE), "the bid's value", Choice(message["ask"]["ask_id"], "offer.term"))]
    assert got[-1]["message"]["tools"][0]["ok"] is True and ledger.state().value("offer.term")["value"] == "60"


async def test_a_set_value_on_a_value_in_no_company_rule_conflict_is_not_held_back(tmp_path):
    c, _ = rule_conflict_ctx(tmp_path, keyed=True)
    run = await run_tool(c, call("set_value", key="offer.ref", value="B", kind="correction", reason="x"))
    assert "error" not in run.result and c.ledger.state().value("offer.ref")["value"] == "B"


def test_the_not_changed_note_names_a_conflict_by_its_title_and_is_never_empty(tmp_path):
    from types import SimpleNamespace

    from fact_extractor.chat.rounds import _not_made_note

    c, card = rule_conflict_ctx(tmp_path)
    c.plan, c.plan_changes = [], {card["id"], "gone"}  # a conflict, and an ID nothing can name
    said: list[str] = []
    s = SimpleNamespace(ctx=c, route=None, tlog=SimpleNamespace(log=lambda *a, **k: None), say=lambda t: said.append(t) or {"type": "text", "delta": t})
    assert _not_made_note(s)  # type: ignore[arg-type]
    assert card["title"] in said[0] and "[" not in said[0] and "gone" in said[0]
    c.plan_changes = set()
    assert _not_made_note(s) == []  # type: ignore[arg-type]
