"""The chat's answer_outline tool: the customer answers an open question of the bid's latest outline. The outline package's
answer_question is played by a stand-in (no model is called); the refusals are the tool's own."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from chatkit import ScriptedChat, call, ctx_of, run_chat, use  # noqa: E402
from outlinekit import bid_view, make_bid  # noqa: E402

from fact_extractor.chat.errors import ToolError  # noqa: E402
from fact_extractor.chat.tools import BY_NAME, run_tool  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.llm import ToolCall  # noqa: E402
from fact_extractor.outline import Answered, OutlineError, Watch  # noqa: E402
from fact_extractor.outline.stored import store_outline, stored_outline, stored_outlines  # noqa: E402
from fact_extractor.summaries import SummaryService  # noqa: E402

ZERO = {"total": 0, "in_parts": 0, "group": 0, "whole": 0, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}
QUESTION = {"finding": "F1", "question": "Where does the price form go?", "found": "The price form is named in two parts.", "buyer_words": [],
            "why_open": "Neither part says it holds the form.", "reason": "r",
            "options": [{"key": "1", "text": "Answer it in the technical part", "change": {"tool": "move_part", "part": "S2", "after": "start"}, "did": "Moved S2"},
                        {"key": "2", "text": "Answer it in the price part", "change": {"tool": "move_part", "part": "S1", "after": "S2"}, "did": "Moved S1"}]}


def record(created: str, questions: list | None = None) -> dict:
    return {"about": "Bid", "created": created, "built_from": "x", "model": "m", "parts": [], "groups": [], "items": [], "totals": {"requirement": ZERO},
            "questions": [QUESTION] if questions is None else questions, "repair": None, "faults": [], "calls": {}, "markdown": "# Outline\n"}


class MadeUpMatrix:
    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return bid_view()


class Answering:
    """Stands in for the outline package's answer_question, and for its two checks: what it was given and what it did."""

    def __init__(self) -> None:
        self.seen: list[dict] = []
        self.fail: str | None = None

    def answerable(self, rec) -> str:
        return "" if rec["questions"] else "the outline has no open question"

    def check_answer(self, rec, *, finding, option, words, closed=None):
        question = next((q for q in rec["questions"] if q["finding"] == finding), None)
        if question is None:
            raise OutlineError(f"no open question with finding {finding}; the open ones are: {', '.join(q['finding'] for q in rec['questions'])}")
        return question

    async def answer_question(self, _client, _ledger, _view, *, record, answer, watch=Watch(), closed=None):
        rec, finding, option, words = record, answer.finding, answer.option, answer.words
        if self.answerable(rec):
            raise OutlineError(self.answerable(rec))
        self.check_answer(rec, finding=finding, option=option, words=words)
        self.seen.append({"id": rec["id"], "finding": finding, "option": option, "words": words})
        if self.fail:
            raise OutlineError(self.fail)
        if watch.progress:
            watch.progress("Applying the answer")
            watch.progress("Checking the outline")
        answer = {"finding": finding, "question": QUESTION["question"], "option": option or "", "answer": "Answer it in the price part",
                  "state": "fixed", "did": ["Moved S1"], "changed": True}
        return Answered({**{k: v for k, v in rec.items() if k != "id"}, "questions": [], "answers": [answer], "answered_from": rec["id"]}, answer)


@pytest.fixture
def answering(monkeypatch):
    a = Answering()
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)
    monkeypatch.setattr("fact_extractor.chat.tools_outline.answer_question", a.answer_question)
    monkeypatch.setattr("fact_extractor.chat.tools_outline.check_answer", a.check_answer)
    return a


def setup(tmp_path, *created: str):
    ledger, _ = make_bid(tmp_path)
    ids = [store_outline(ledger.bid.paths, record(c))["id"] for c in created]
    return ledger, ctx_of(ledger, SummaryService(ScriptedChat())), ids


async def test_answering_stores_a_new_outline_and_tells_the_summary_and_what_was_done(tmp_path, answering):
    ledger, ctx, (old,) = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    got = await use(ctx, "answer_outline", finding="F1", option="2")
    new = got["outline_id"]
    assert new != old and stored_outlines(ledger.bid.paths) == {old, new} and got["marker"] == f"[[outline:{new}]]"
    assert answering.seen == [{"id": old, "finding": "F1", "option": "2", "words": None}]
    assert got["questions"] == [] and got["answered"] == {"question": "Where does the price form go?", "answer": "Answer it in the price part", "did": ["Moved S1"]}
    assert "changed" not in got and "said" not in got and got["answers"] == [{"question": QUESTION["question"], "answer": "Answer it in the price part", "changed": True}]
    assert text(stored_outline(ledger.bid.paths, new), "answered_from") == old and BY_NAME["answer_outline"].changes == ("outlines",)


async def test_the_customers_own_words_are_passed_on(tmp_path, answering):
    _, ctx, _ids = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    await use(ctx, "answer_outline", finding="F1", words="Put it in the annex")
    assert answering.seen[0]["words"] == "Put it in the annex" and answering.seen[0]["option"] is None


async def test_the_customer_sees_the_progress_lines_while_the_answer_is_applied(tmp_path, answering):
    ledger, ctx, _ids = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    events = await run_chat(ledger, ctx.summaries, ScriptedChat([call("answer_outline", finding="F1", option="1")], ["Done."]))
    kinds = [e["type"] for e in events]
    assert kinds[:3] == ["progress", "progress", "tool"] and [e["text"] for e in events[:2]] == ["Applying the answer", "Checking the outline"]
    assert events[0]["name"] == "answer_outline" and events[2]["ok"] is True and events[2]["label"] == "Answered the outline's question"


async def test_it_refuses_to_run_with_another_tool_in_the_same_reply(tmp_path, answering):
    ledger, ctx, _ids = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    ctx.other_calls = 2
    result = await run_tool(ctx, ToolCall("c1", "answer_outline", json.dumps({"finding": "F1", "option": "1"})))
    assert result.result == {"error": "call answer_outline alone, in its own reply: it takes several minutes, so no other tool may be called in the same reply"}
    assert answering.seen == [] and len(stored_outlines(ledger.bid.paths)) == 1


async def test_no_outline_stored_says_to_make_one(tmp_path, answering):
    _, ctx, _ids = setup(tmp_path)
    with pytest.raises(ToolError, match="^no outline has been made for this bid: call outline to make one$"):
        await use(ctx, "answer_outline", finding="F1", option="1")


async def test_an_unknown_outline_id_lists_the_stored_ones(tmp_path, answering):
    _, ctx, (old,) = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    with pytest.raises(ToolError, match=f"^no outline o_0123456789 for this bid; the stored outlines are: {old}$"):
        await use(ctx, "answer_outline", finding="F1", option="1", outline_id="o_0123456789")


async def test_an_outline_that_was_replaced_is_refused_and_names_the_one_to_answer_in(tmp_path, answering):
    ledger, ctx, (old, new) = setup(tmp_path, "2026-12-06T10:00:00+00:00", "2026-12-06T11:00:00+00:00")
    with pytest.raises(ToolError, match=f"^outline {old} was replaced by {new}: answer its question there$"):
        await use(ctx, "answer_outline", finding="F1", option="1", outline_id=old)
    assert answering.seen == [] and len(stored_outlines(ledger.bid.paths)) == 2


async def test_what_the_outline_package_refuses_is_passed_through_and_nothing_is_stored(tmp_path, answering):
    ledger, ctx, _ids = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    with pytest.raises(ToolError, match="^no open question with finding F9; the open ones are: F1$"):
        await use(ctx, "answer_outline", finding="F9", option="1")
    answering.fail = "the bid has changed since the outline was made: make the outline again"
    with pytest.raises(ToolError, match="^the bid has changed since the outline was made: make the outline again$"):
        await use(ctx, "answer_outline", finding="F1", option="1")
    assert len(stored_outlines(ledger.bid.paths)) == 1


async def test_an_outline_with_nothing_to_answer_is_refused_with_the_reason(tmp_path, answering, monkeypatch):
    ledger, _ = make_bid(tmp_path)
    store_outline(ledger.bid.paths, record("2026-12-06T10:00:00+00:00", questions=[]))
    ctx = ctx_of(ledger, SummaryService(ScriptedChat()))
    with pytest.raises(ToolError, match="^the outline has no open question$"):
        await use(ctx, "answer_outline", finding="F1", option="1")


@pytest.mark.parametrize(("args", "why"), [
    ({"option": "S1"}, "finding: required"),
    ({"finding": "", "option": "S1"}, "finding: String should have at least 1 character"),
    ({"finding": "F1", "words": ""}, "words: String should have at least 1 character"),
    ({"finding": "F1", "words": "x" * 501}, "words: String should have at most 500 characters"),
    ({"finding": "F1", "option": "S1", "outline_id": "../x"}, "outline_id: String should match pattern"),
    ({"finding": "F1", "option": "S1", "choice": "S1"}, "unknown argument choice; the arguments are: finding, option, words, outline_id"),
])
async def test_bad_arguments_are_refused_and_say_what_to_send(tmp_path, answering, args, why):
    _, ctx, _ids = setup(tmp_path, "2026-12-06T10:00:00+00:00")
    result = await run_tool(ctx, ToolCall("c1", "answer_outline", json.dumps(args)))
    assert result.event["ok"] is False and why in result.result["error"] and answering.seen == []
