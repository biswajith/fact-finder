"""`check_company_rules` in a bid's chat: the check of the Conflicts page's "Check again", from the chat. A scripted model; no key."""

import re
import sys
from pathlib import Path

import pytest
from chatkit import ctx_of, use
from conftest import ScriptedClient, task_name
from rulekit import add_rules, bid_with_cards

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


async def test_an_edit_to_a_fact_in_a_company_rule_conflict_is_sent_back_once_without_pointing_to_resolve(tmp_path):
    layout = Layout(tmp_path / "runs")
    add_rules(layout)
    c = ctx_of(Ledger(bid_with_cards(layout)), ModelHolder(Scripted()))
    card = next(x for x in c.ledger.state().conflicts if x.get("origin") == "policy" and x.get("fact_ids"))
    fact_id = card["fact_ids"][0]
    c.plan, c.plan_changes = [], {fact_id}  # the guard runs while a plan that lists the fact runs
    text = c.ledger.state().get(fact_id)["text"] + " (reworded)"
    run = await run_tool(c, call("edit_fact", fact_id=fact_id, text=text, reason="customer asked"))
    said = run.result["error"]
    assert "company-rule conflict" in said and card["id"] in said and "click on its card" in said and "resolve_conflict" not in said
    again = await run_tool(c, call("edit_fact", fact_id=fact_id, text=text, reason="customer asked"))
    assert "error" not in again.result or "company-rule conflict" not in again.result["error"]  # once per fact


def test_a_headless_turn_gets_the_system_prompt_without_the_skills_rule():
    from fact_extractor.chat.prompt import system_prompt

    plain, full = system_prompt(skills=False), system_prompt()
    assert "\n24. " not in plain and "use_skill" not in plain and "company-rules:" not in plain
    assert full.replace(full[full.index("\n24. "):full.index("\n\nFact categories:")], "") == plain
    assert plain.splitlines()[-1] == "The current counts of facts and open conflicts come in a \"Current state\" message just before each customer message."
