"""The chat's outline and get_outline tools through the tool table, with a scripted model and the made-up bid of the outline tests
(its compliance matrix view is built by hand). No real model is called."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

import runkit  # noqa: E402  (tests/outline/runkit.py)
from chatkit import ScriptedChat, call, ctx_of, run_chat, types, use  # noqa: E402
from outlinekit import bid_view, make_bid  # noqa: E402

from fact_extractor.chat.errors import ToolError  # noqa: E402
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, run_tool  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.llm import ToolCall  # noqa: E402
from fact_extractor.outline.stored import stored_outline, stored_outlines  # noqa: E402
from fact_extractor.summaries import SummaryService  # noqa: E402


class MadeUpMatrix:
    """The matrix service of the made-up bid: its view is the one outlinekit builds by hand."""

    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return bid_view()


@pytest.fixture(autouse=True)
def matrix(monkeypatch):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)


def setup(tmp_path, **replies):
    ledger, _ = make_bid(tmp_path)
    return ledger, ctx_of(ledger, SummaryService(runkit.bot(**replies)))


async def made(tmp_path):
    ledger, ctx = setup(tmp_path)
    return ledger, ctx, await use(ctx, "outline")


async def test_an_outline_is_made_stored_and_told_with_its_marker_and_counts(tmp_path):
    ledger, ctx, got = await made(tmp_path)
    oid = got["outline_id"]
    assert list(got) == ["outline_id", "parts", "left_out", "sending", "not_placed", "questions", "faults", "marker"]
    assert got["marker"] == f"[[outline:{oid}]]" and oid.startswith("o_") and stored_outlines(ledger.bid.paths) == {oid}
    assert got["parts"] == [{"key": "S1", "title": "3 Technical", "kind": "section", "proposed": False, "returned_as": [], "items": 11},
                            {"key": "S2", "title": "4 Management", "kind": "section", "proposed": False, "returned_as": [], "items": 0},
                            {"key": "S3", "title": "Form P Price form", "kind": "section", "proposed": False, "returned_as": [], "items": 0}]
    assert (got["left_out"], got["sending"], got["not_placed"], got["questions"], got["faults"]) == (1, 0, 0, [], 3)  # three cites the made-up bid has no lines for
    record = stored_outline(ledger.bid.paths, oid)
    assert record["about"] == "the whole response" and record["markdown"].startswith("# Outline for the whole response")
    assert BY_NAME["outline"].changes == ("outlines",) and BY_NAME["get_outline"].changes == ()  # making one is a step of the plan


async def test_an_outline_says_what_it_covers_when_asked(tmp_path):
    ledger, ctx = setup(tmp_path)
    got = await use(ctx, "outline", about="the technical volume")
    assert stored_outline(ledger.bid.paths, got["outline_id"])["about"] == "the technical volume"


async def test_the_customer_sees_each_step_while_the_outline_is_made(tmp_path):
    _, ctx = setup(tmp_path)
    lines: list[str] = []
    ctx.progress = lines.append
    await use(ctx, "outline")
    assert lines == ["Reading the bid: 12 items to place", "Finding the parts of the response", "Placing 10 items in 3 parts", "Checking the outline",
                     "Writing what goes in each of the 3 parts", "Putting the outline together"]


async def test_progress_events_come_before_the_tool_event_in_a_turn(tmp_path):
    ledger, ctx = setup(tmp_path)
    events = await run_chat(ledger, ctx.summaries, ScriptedChat([call("outline")], ["Done."]))
    kinds = types(events)
    assert kinds[:7] == ["progress"] * 6 + ["tool"] and events[0]["name"] == "outline" and events[0]["text"].startswith("Reading the bid")
    assert events[6]["ok"] is True and events[6]["label"] == "Made the outline"


@pytest.mark.parametrize(("args", "why"), [
    ({"about": ""}, "about: String should have at least 1 character"),
    ({"about": "x" * 81}, "about: String should have at most 80 characters"),
    ({"scope": "all"}, "unknown argument scope; the arguments are: about"),
])
async def test_outline_refuses_bad_arguments_and_says_what_to_send(tmp_path, args, why):
    ledger, ctx = setup(tmp_path)
    result = await run_tool(ctx, ToolCall("c1", "outline", json.dumps(args)))
    assert result.event["ok"] is False and why in result.result["error"] and stored_outlines(ledger.bid.paths) == set()


async def test_outline_refuses_to_run_with_another_tool_in_the_same_reply(tmp_path):
    ledger, ctx = setup(tmp_path)
    ctx.other_calls = 2
    result = await run_tool(ctx, ToolCall("c1", "outline", "{}"))
    assert result.result == {"error": "call outline alone, in its own reply: it takes several minutes, so no other tool may be called in the same reply"}
    assert ctx.progress is None and stored_outlines(ledger.bid.paths) == set()
    ctx.other_calls = 1  # alone (ask_customer is not counted)
    assert "outline_id" in (await run_tool(ctx, ToolCall("c2", "outline", "{}"))).result


async def test_two_calls_in_one_reply_refuse_the_outline_and_still_run_the_other(tmp_path):
    ledger, ctx = setup(tmp_path)
    events = await run_chat(ledger, ctx.summaries, ScriptedChat([call("outline", "c1"), call("get_outline", "c2")], ["Done."]))
    tools = [e for e in events if e["type"] == "tool"]
    assert [(e["name"], e["ok"]) for e in tools] == [("outline", False), ("get_outline", False)]
    assert "call outline alone" in tools[0]["label"] and "no outline has been made for this bid" in tools[1]["label"]
    assert not any(e["type"] == "progress" for e in events) and stored_outlines(ledger.bid.paths) == set()


async def test_an_outline_that_cannot_be_made_is_refused_with_why_and_nothing_is_stored(tmp_path):
    ledger, ctx = setup(tmp_path, structure=lambda user, n: {"parts": []})
    with pytest.raises(ToolError, match="the outline could not be made: there is no list of parts"):
        await use(ctx, "outline")
    assert stored_outlines(ledger.bid.paths) == set()


async def test_an_internal_fact_in_the_request_stops_the_outline(tmp_path):
    _, ctx = setup(tmp_path)
    with pytest.raises(ToolError, match="an internal fact is in a prompt: A requirement the buyer said on a call"):
        await use(ctx, "outline", about="A requirement the buyer said on a call"[:80])


# --- get_outline ---------------------------------------------------------------------------------------------------------------


async def test_get_outline_without_one_says_to_make_it(tmp_path):
    _, ctx = setup(tmp_path)
    with pytest.raises(ToolError, match="^no outline has been made for this bid: call outline to make one$"):
        await use(ctx, "get_outline")
    with pytest.raises(ToolError, match="^no outline o_0123456789 for this bid; none is stored: call outline to make one$"):
        await use(ctx, "get_outline", outline_id="o_0123456789")


async def test_get_outline_gives_the_latest_or_the_one_asked_for_with_the_same_summary_and_stale_false(tmp_path):
    ledger, ctx, first = await made(tmp_path)
    latest = await use(ctx, "get_outline")
    assert latest == {**first, "stale": False}
    assert await use(ctx, "get_outline", outline_id=first["outline_id"]) == latest


class EverySecond:
    """A clock that is one second later each time it is read: two outlines made in a test do not share a second."""

    n = 0

    @classmethod
    def now(cls, tz=None):
        cls.n += 1
        return datetime(2026, 12, 6, 10, 0, cls.n, tzinfo=timezone.utc)


async def test_the_latest_outline_is_the_one_made_last_and_an_unknown_id_names_the_stored_ones(tmp_path, monkeypatch):
    monkeypatch.setattr("fact_extractor.outline.run.datetime", EverySecond)
    ledger, ctx, first = await made(tmp_path)
    second = await use(ctx, "outline", about="a second outline")
    assert (await use(ctx, "get_outline"))["outline_id"] == second["outline_id"]
    assert (await use(ctx, "get_outline", outline_id=first["outline_id"]))["outline_id"] == first["outline_id"]
    ids = ", ".join(sorted({first["outline_id"], second["outline_id"]}))
    with pytest.raises(ToolError, match=f"^no outline o_0123456789 for this bid; the stored outlines are: {ids}$"):
        await use(ctx, "get_outline", outline_id="o_0123456789")


async def test_get_outline_refuses_an_id_that_is_not_one(tmp_path):
    _, ctx, _ = await made(tmp_path)
    result = await run_tool(ctx, ToolCall("c1", "get_outline", json.dumps({"outline_id": "../manifest"})))
    assert "outline_id: String should match pattern" in result.result["error"] and "o_ and ten hex digits" in result.result["error"]


async def test_get_outline_with_a_part_gives_that_part_in_full(tmp_path):
    ledger, ctx, got = await made(tmp_path)
    part = await use(ctx, "get_outline", part="S1")
    assert part["outline_id"] == got["outline_id"] and (part["key"], part["title"], part["kind"], part["group"]) == ("S1", "3 Technical", "section", "")
    assert part["plan"]["what_it_is"] == "A part" and part["plan_faults"] == [] and part["rules"] == [] and part["returned_as"] == []
    assert [i["label"] for i in part["items"]] == ["R1", "R2", "R3", "R4", "R6", "R7", "C1", "C2", "G1", "G2", "G3"]
    r1 = part["items"][0]
    assert r1 == {"label": "R1", "list": "requirement", "text": "Report positions", "fact_ids": ["f_r1"]}
    assert (await use(ctx, "get_outline", part="S2"))["items"] == []


async def test_get_outline_with_an_unknown_part_lists_the_parts(tmp_path):
    _, ctx, got = await made(tmp_path)
    with pytest.raises(ToolError, match=f"^no part S9 in outline {got['outline_id']}; the parts are: S1, S2, S3$"):
        await use(ctx, "get_outline", part="S9")


async def test_get_outline_says_stale_when_a_fact_changed_after_the_outline_was_made(tmp_path):
    ledger, ctx, got = await made(tmp_path)
    assert (await use(ctx, "get_outline"))["stale"] is False
    ledger.delete("f_r2")  # a requirement the outline placed
    again = await use(ctx, "get_outline")
    assert again["stale"] is True and again["outline_id"] == got["outline_id"] and text(again, "marker") == got["marker"]


def test_the_open_questions_are_told_with_their_finding_and_the_keys_and_labels_of_their_options():
    from fact_extractor.chat.tools_outline import _summary

    record = {"id": "o_0123456789", "parts": [], "totals": {"requirement": {"left_out": 2, "sending": 4, "not_placed": 1}, "gate": {"left_out": 1, "not_placed": 0}},  # a gate counted before there was "sending"
              "questions": [{"question": "Which part holds the form?", "finding": "f1", "options": [{"key": "S1", "label": "S1 Technical"}, {"key": "S2", "label": "S2 Price"}]}],
              "faults": [{"step": "x", "fault": "y"}]}
    assert _summary(record) == {"outline_id": "o_0123456789", "parts": [], "left_out": 3, "sending": 4, "not_placed": 1, "faults": 1,
                                "questions": [{"finding": "f1", "question": "Which part holds the form?",
                                               "options": [{"key": "S1", "label": "S1 Technical"}, {"key": "S2", "label": "S2 Price"}]}],
                                "marker": "[[outline:o_0123456789]]"}


async def test_while_exploring_the_outline_is_refused_so_one_turn_makes_it_once(tmp_path):
    ledger, ctx = setup(tmp_path)
    ctx.exploring = True
    for name in ("outline", "answer_outline"):
        assert name not in READ_TOOLS
        result = await run_tool(ctx, ToolCall("c1", name, "{}"))
        assert result.event["ok"] is False and "Put this change in the plan as a step" in result.result["error"]
    assert stored_outlines(ledger.bid.paths) == set()
