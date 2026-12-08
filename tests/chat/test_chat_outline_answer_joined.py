"""The answer to an open question of an outline, with the three pieces joined: a real outline made by the outline package (the richer
bid: one question whose option 1 merges the management part into the price form and whose option 2 keeps the outline as it is), the
chat tools answer_outline and get_outline, and the API that shows and checks it. Only the model is played (the scripted bot); the
matrix view is the richer bid's."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from apikit import client, create_app, make_services, settings_for  # noqa: E402
from chatkit import ScriptedChat, ctx_of, use  # noqa: E402
from outlinekit import rich_view  # noqa: E402
from runkit import OPTIONS, bot, plan_answer  # noqa: E402
from test_outline_answer import MERGE, asked_outline, settle  # noqa: E402

from fact_extractor.api.wire import OutlineOut  # noqa: E402
from fact_extractor.chat.errors import ToolError  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.outline.stored import closed_questions, store_outline, stored_outline, stored_outlines  # noqa: E402
from fact_extractor.summaries import SummaryService  # noqa: E402

BID = "/api/bids/b1"
LEFT = "Your answer leaves the outline as it is, so no new outline was stored."


class MadeUpMatrix:
    """The matrix view of the richer bid; the outline was made from the same one."""

    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return rich_view()


@pytest.fixture(autouse=True)
def matrix(monkeypatch):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)


async def stored_asked(tmp_path):
    """A real outline with one open question, stored in the bid: the ledger, the question and the stored record."""
    ledger, _view, made = await asked_outline(tmp_path)
    stored = store_outline(ledger.bid.paths, {k: v for k, v in made.items() if k != "id"})
    return ledger, stored["questions"][0], stored


def ctx_with_progress(ledger, repair=settle(MERGE)):
    ctx = ctx_of(ledger, SummaryService(bot(repair=repair, plan=lambda user, n: plan_answer(user))))
    said: list[str] = []
    ctx.progress = said.append
    return ctx, said


async def test_an_option_that_changes_the_outline_stores_a_second_outline(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    ctx, said = ctx_with_progress(ledger)
    got = await use(ctx, "answer_outline", finding=text(question, "finding"), option="1")
    new = got["outline_id"]
    assert new != old["id"] and stored_outlines(ledger.bid.paths) == {old["id"], new} and got["marker"] == f"[[outline:{new}]]"
    kept = stored_outline(ledger.bid.paths, new)
    assert text(kept, "answered_from") == old["id"] and kept["questions"] == [] and [p["key"] for p in kept["parts"]] == ["S1", "S3"]
    assert got["questions"] == [] and "changed" not in got and "said" not in got
    assert got["answered"] == {"question": question["question"], "answer": OPTIONS[0]["text"],
                               "did": ["Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"]}
    assert got["answers"] == [{"question": question["question"], "answer": OPTIONS[0]["text"], "changed": True}]
    assert said[0] == "Applying your answer"


async def test_the_customers_own_words_answer_it_too(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    ctx, said = ctx_with_progress(ledger)
    got = await use(ctx, "answer_outline", finding=text(question, "finding"), words="the form is the price part")
    new = got["outline_id"]
    assert new != old["id"] and stored_outlines(ledger.bid.paths) == {old["id"], new} and got["marker"] == f"[[outline:{new}]]"
    kept = stored_outline(ledger.bid.paths, new)
    assert text(kept, "answered_from") == old["id"] and kept["questions"] == []
    assert got["answered"]["question"] == question["question"] and got["answered"]["answer"] == "the form is the price part"
    assert got["answered"]["did"] and said


async def test_an_option_that_changes_nothing_stores_nothing_closes_the_question_and_says_so(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    ctx, said = ctx_with_progress(ledger)
    finding = text(question, "finding")
    got = await use(ctx, "answer_outline", finding=finding, option="2")
    assert stored_outlines(ledger.bid.paths) == {old["id"]} and got["outline_id"] == old["id"] and got["marker"] == f"[[outline:{old['id']}]]"
    assert (got["changed"], got["said"], got["questions"]) == (False, LEFT, [])
    assert got["answered"] == {"question": question["question"], "answer": OPTIONS[1]["text"], "did": []}
    assert list(closed_questions(ledger.bid.paths, old["id"])) == [finding] and said == []  # no model call, no progress
    told = await use(ctx, "get_outline")
    assert told["outline_id"] == old["id"] and told["questions"] == [] and told["stale"] is False
    assert told["answers"] == [{"question": question["question"], "answer": OPTIONS[1]["text"], "changed": False}]
    with pytest.raises(ToolError, match=f"^finding {finding} was already answered \\({OPTIONS[1]['text']}\\); this outline has no open question for it$"):
        await use(ctx, "answer_outline", finding=finding, option="1")


async def test_the_page_can_answer_the_outline_until_it_is_answered_and_then_shows_the_answer(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root), make_services(root))) as c:
        async def view(oid):
            return OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())

        before = await view(old["id"])
        assert before.answerable is True and [q.finding for q in before.questions] == [text(question, "finding")]
        assert [(o.key, o.label, o.changes) for o in before.questions[0].options] == [("1", OPTIONS[0]["text"], True), ("2", OPTIONS[1]["text"], False)]
        assert before.questions[0].found and before.questions[0].why_open and len(before.questions[0].buyer_words) == 2
        ctx, _said = ctx_with_progress(ledger)
        new = (await use(ctx, "answer_outline", finding=text(question, "finding"), option="1"))["outline_id"]
        assert (await view(old["id"])).answerable is False
        after = await view(new)
        assert after.answerable is True and after.questions == []
        assert [(a.question, a.answer, a.changed) for a in after.answers] == [(question["question"], OPTIONS[0]["text"], True)]


async def test_a_click_on_the_real_outlines_question_is_checked_before_the_chat_streams(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    root = tmp_path / "runs"
    finding = text(question, "finding")
    app = create_app(settings_for(root, compose_effort=None), make_services(root, chat=ScriptedChat(["Thanks."])))
    async with client(app) as c:
        wrong = await c.post(f"{BID}/chat", json={"message": "x", "outline_choice": {"outline_id": old["id"], "finding": finding, "option": "S3"}})
        assert wrong.status_code == 400 and wrong.json()["detail"] == (
            f"option: 'S3' is not an option of this question; send one of: 1 ({OPTIONS[0]['text']}); 2 ({OPTIONS[1]['text']})")
        assert (await c.get(f"{BID}/chat")).json() == []
        good = await c.post(f"{BID}/chat", json={"message": "Merge", "outline_choice": {"outline_id": old["id"], "finding": finding, "option": "1"}})
        assert good.status_code == 200, good.text


async def test_a_click_on_a_question_answered_with_no_change_is_refused_with_the_answer(tmp_path):
    ledger, question, old = await stored_asked(tmp_path)
    finding = text(question, "finding")
    ctx, _said = ctx_with_progress(ledger)
    await use(ctx, "answer_outline", finding=finding, option="2")
    root = tmp_path / "runs"
    async with client(create_app(settings_for(root, compose_effort=None), make_services(root, chat=ScriptedChat(["x"])))) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{old['id']}")).json())
        assert view.questions == [] and [(a.answer, a.changed) for a in view.answers] == [(OPTIONS[1]["text"], False)]
        r = await c.post(f"{BID}/chat", json={"message": "x", "outline_choice": {"outline_id": old["id"], "finding": finding, "option": "1"}})
        assert r.status_code == 400 and r.json()["detail"] == f"finding {finding} was already answered ({OPTIONS[1]['text']}); this outline has no open question for it"
        assert (await c.get(f"{BID}/chat")).json() == []
