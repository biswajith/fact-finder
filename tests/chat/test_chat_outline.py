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
from fact_extractor.chat.holder import ModelHolder  # noqa: E402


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
    return ledger, ctx_of(ledger, ModelHolder(runkit.bot(**replies)))


async def made(tmp_path):
    ledger, ctx = setup(tmp_path)
    return ledger, ctx, await use(ctx, "outline")


async def test_an_outline_is_made_stored_and_told_with_its_marker_and_counts(tmp_path):
    ledger, ctx, got = await made(tmp_path)
    oid = got["outline_id"]
    assert list(got) == ["outline_id", "parts", "left_out", "sending", "not_placed", "owners", "no_owner", "no_reviewer", "questions", "answers", "instructions", "conflicts",
                         "faults", "marker"]
    assert got["marker"] == f"[[outline:{oid}]]" and oid.startswith("o_") and stored_outlines(ledger.bid.paths) == {oid}
    none = {"proposed": False, "returned_as": [], "items": 0, "mentioned": 0, "criteria": 0, "owner": "", "reviewer": "", "budget": "", "due": "",
            "status": "Not started"}
    assert got["parts"] == [{"number": 1, "key": "S1", "title": "3 Technical", "kind": "section", **none, "items": 8, "criteria": 2},  # R2 is answered as its twin G1
                            {"number": 2, "key": "S2", "title": "4 Management", "kind": "section", **none},
                            {"number": 3, "key": "S3", "title": "Form P Price form", "kind": "section", **none}]
    assert (got["left_out"], got["sending"], got["not_placed"], got["questions"], got["answers"], got["instructions"], got["conflicts"],
            got["faults"]) == (1, 0, 0, [], [], [], [], 3)  # three cites the made-up bid has no lines for
    record = stored_outline(ledger.bid.paths, oid)
    assert record["about"] == "the whole response" and record["markdown"].startswith("# Outline for the whole response")
    assert BY_NAME["outline"].changes == ("outlines",) and BY_NAME["get_outline"].changes == ()  # making one is a step of the plan


async def test_an_outline_says_what_it_covers_when_asked(tmp_path):
    ledger, ctx = setup(tmp_path)
    got = await use(ctx, "outline", about="the technical volume")
    assert stored_outline(ledger.bid.paths, got["outline_id"])["about"] == "the technical volume"


async def test_an_up_to_date_outline_of_the_same_coverage_is_read_not_made_again_unless_new_is_true(tmp_path):
    ledger, ctx, first = await made(tmp_path)
    oid = first["outline_id"]
    with pytest.raises(ToolError, match=f"^the bid already has an up-to-date outline of the whole response: {oid}, with 3 parts. Read it with get_outline"):
        await use(ctx, "outline")
    assert stored_outlines(ledger.bid.paths) == {oid}
    other = await use(ctx, "outline", about="the technical volume")  # another coverage is a new outline
    assert other["outline_id"] != oid
    again = await use(ctx, "outline", new=True)  # a deliberate rebuild still works (the made-up bid gives the same outline, so the same ID)
    assert again["outline_id"] == oid and again["parts"] == first["parts"]


async def test_a_stale_outline_is_made_again_without_new(tmp_path):
    ledger, ctx, first = await made(tmp_path)
    ledger.delete("f_r2")  # the bid changed since the outline was made
    again = await use(ctx, "outline")
    assert again["outline_id"] != first["outline_id"]


async def test_the_customer_sees_each_step_while_the_outline_is_made(tmp_path):
    _, ctx = setup(tmp_path)
    lines: list[str] = []
    ctx.progress = lines.append
    await use(ctx, "outline")
    assert [line for line in lines if line.startswith("Step ")] == [
        "Step 1 of 5: Reading what the buyer asks for", "Step 2 of 5: Finding the parts of the response", "Step 3 of 5: Placing each requirement in a part",
        "Step 4 of 5: Checking the outline and putting it right", "Step 5 of 5: Putting the outline together"]
    assert [line for line in lines if line.startswith("Part ")] == ["Part 1 of 3: 3 Technical", "Part 2 of 3: 4 Management", "Part 3 of 3: Form P Price form"]
    assert "Placed 10 of 11 items; 1 kept out of the parts" in lines and not any(line.startswith("Written: ") or "Writing" in line for line in lines)


async def test_progress_events_come_before_the_tool_event_in_a_turn(tmp_path):
    ledger, ctx = setup(tmp_path)
    events = await run_chat(ledger, ctx.holder, ScriptedChat([call("outline")], ["Done."]))
    kinds = types(events)
    n = kinds.index("tool")
    assert n > 6 and set(kinds[:n]) == {"progress", "outline_build"} and events[0]["name"] == "outline"
    assert events[0]["text"] == "Step 1 of 5: Reading what the buyer asks for"
    assert events[n]["ok"] is True and events[n]["label"] == "Made the outline"


async def test_the_outline_as_it_is_built_streams_in_order_with_the_lines_and_is_not_kept_in_the_message(tmp_path):
    ledger, ctx = setup(tmp_path)
    events = await run_chat(ledger, ctx.holder, ScriptedChat([call("outline")], ["Done."]))
    told = events[:types(events).index("tool")]
    assert {e["name"] for e in told} == {"outline"} and {e["type"] for e in told} == {"progress", "outline_build"}
    built = [e["event"]["kind"] for e in told if e["type"] == "outline_build"]
    assert built[:3] == ["read", "prescribed", "parts"] and "written" not in built and "items" in built
    said = [e["text"] if e["type"] == "progress" else e["event"]["kind"] for e in told]
    assert said[1:3] == ["Found 7 requirements, 3 pass/fail conditions, 2 scoring criteria and no rules on submission and layout", "read"]
    assert said[said.index("The buyer sets out 3 parts of the response") + 1] == "prescribed"
    assert said.index("parts") == said.index("Part 3 of 3: Form P Price form") + 1
    assert "outline_build" not in json.dumps(events[-1]["message"]) and '"kind": "read"' not in json.dumps(events[-1]["message"])


@pytest.mark.parametrize(("args", "why"), [
    ({"about": ""}, "about: String should have at least 1 character"),
    ({"about": "x" * 81}, "about: String should have at most 80 characters"),
    ({"scope": "all"}, "unknown argument scope; the arguments are: about, new"),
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
    events = await run_chat(ledger, ctx.holder, ScriptedChat([call("outline", "c1"), call("get_outline", "c2")], ["Done."]))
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
    assert not any(k in part for k in ("plan", "plan_faults", "guidance")) and part["rules"] == [] and part["returned_as"] == []
    assert [i["label"] for i in part["items"]] == ["R1", "R3", "R4", "R6", "R7", "C1", "C2", "G1", "G2", "G3"]  # in full, then scored here
    assert (part["also"], part["criteria"]) == ([], ["C1", "C2"])
    r1, g1 = part["items"][0], part["items"][7]
    assert r1 == {"label": "R1", "list": "requirement", "text": "Report positions", "fact_ids": ["f_r1"], "same_as": "", "conflicts": []}
    assert (g1["label"], g1["same_as"]) == ("G1", "R2")
    assert (await use(ctx, "get_outline", part="S2"))["items"] == []


async def test_get_outline_with_an_unknown_part_lists_the_parts(tmp_path):
    _, ctx, got = await made(tmp_path)
    with pytest.raises(ToolError, match=f"^no part S9 in outline {got['outline_id']}; the parts are \\(number. key title\\): 1. S1 3 Technical; 2. S2 4 Management; 3. S3 Form P Price form$"):
        await use(ctx, "get_outline", part="S9")


async def test_get_outline_says_stale_when_a_fact_changed_after_the_outline_was_made(tmp_path):
    ledger, ctx, got = await made(tmp_path)
    assert (await use(ctx, "get_outline"))["stale"] is False
    ledger.delete("f_r2")  # a requirement the outline placed
    again = await use(ctx, "get_outline")
    assert again["stale"] is True and again["outline_id"] == got["outline_id"] and text(again, "marker") == got["marker"]


QUESTION = {"finding": "M1-a1b2c3", "question": "Should the management part be answered in the price form?",
            "found": "The management part and the price form both describe the monthly service.",
            "buyer_words": [{"words": "Explain how the service is run each month.", "found_in": "d1:p3.2"},
                            {"words": "Complete Form P with a price for every line.", "found_in": "d1:p4.2"}],
            "why_open": "Neither line says where the management answer belongs.", "reason": "r",
            "options": [{"key": "1", "text": "Answer the management part in the price form", "change": {"tool": "merge_parts", "keep": "S3", "drop": "S2"},
                         "did": "Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"},
                        {"key": "2", "text": "Keep the management part as its own section", "change": None, "did": ""}]}


def test_the_summary_tells_each_open_question_in_full_the_answers_and_the_open_conflicts():
    from fact_extractor.chat.tools_outline import _summary

    later = {**QUESTION, "finding": "M1-d4e5f6", "question": "Should the technical part come last?"}
    told = [("R1", "requirement", "left_out", ""), ("R2", "requirement", "sending", ""), ("R3", "requirement", "sending", "G1"),
            ("G1", "gate", "sending", "R3"), ("G2", "gate", "not_placed", ""), ("C1", "criterion", "not_placed", "")]  # a twin once, C1 no item
    record = {"id": "o_0123456789", "items": [{"label": a, "list": b, "where": c, "same_as": d} for a, b, c, d in told],
              "parts": [{"key": "S1", "title": "Technical", "kind": "section", "returned_as": [], "items": ["R1", "R2"], "also": ["R3"], "criteria": ["C1"]}],
              "questions": [QUESTION, later], "faults": [{"step": "x", "fault": "y"}],
              "answers": [{"finding": "M1-000000", "question": "Which volume?", "option": "1", "answer": "The first", "state": "fixed", "did": ["x"], "changed": True}]}
    closed = {"M1-d4e5f6": {"option": "2", "answer": "Keep the order", "at": "2026-12-07T10:00:00+00:00"}}
    links = [{"conflict_id": "d:0123456789", "title": "Two page limits", "internal": False, "labels": ["R1"], "parts": ["S1"]}]
    assert _summary(record, closed, links) == {
        "outline_id": "o_0123456789", "left_out": 1, "sending": 2, "not_placed": 1, "faults": 1, "marker": "[[outline:o_0123456789]]",
        "parts": [{"number": 1, "key": "S1", "title": "Technical", "kind": "section", "proposed": False, "returned_as": [], "items": 2, "mentioned": 1, "criteria": 1,
                   "owner": "", "reviewer": "", "budget": "", "due": "", "status": "Not started"}],
        "owners": {"whole": "", "sending": ""}, "no_owner": 1, "no_reviewer": 1,
        "questions": [{"finding": "M1-a1b2c3", "question": QUESTION["question"], "found": QUESTION["found"],
                       "buyer_words": ["Explain how the service is run each month.", "Complete Form P with a price for every line."],
                       "why_open": QUESTION["why_open"],
                       "options": [{"key": "1", "label": "Answer the management part in the price form", "changes": True,
                                    "did": "Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"},
                                   {"key": "2", "label": "Keep the management part as its own section", "changes": False, "did": ""}]}],
        "answers": [{"question": "Which volume?", "answer": "The first", "changed": True},
                    {"question": "Should the technical part come last?", "answer": "Keep the order", "changed": False}],
        "instructions": [], "conflicts": links}


async def test_while_exploring_the_outline_is_refused_so_one_turn_makes_it_once(tmp_path):
    ledger, ctx = setup(tmp_path)
    ctx.exploring = True
    for name in ("outline", "answer_outline"):
        assert name not in READ_TOOLS
        result = await run_tool(ctx, ToolCall("c1", name, "{}"))
        assert result.event["ok"] is False and "Put this change in the plan as a step" in result.result["error"]
    assert stored_outlines(ledger.bid.paths) == set()
