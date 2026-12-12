"""The chat's plan_outline tool: owner, reviewer, pages, draft due date and status set by code on sections of the latest outline,
with no model call and no new outline; its contract (sections by number or key, formats, all or nothing), the earlier values for an
undo, the warning when a section's owner is its reviewer, and what get_outline tells of the fields. No real model is called."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from chatkit import ctx_of, use  # noqa: E402
from outlinekit import rich_view  # noqa: E402
from runkit import plain_bot, plain_outline  # noqa: E402

from fact_extractor.chat import tooltext  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402
from fact_extractor.chat.tools import BY_NAME, READ_TOOLS, run_tool  # noqa: E402
from fact_extractor.domain.records import text  # noqa: E402
from fact_extractor.llm import ToolCall  # noqa: E402
from fact_extractor.outline.stored import stored_outline, stored_outlines, store_outline  # noqa: E402


class MadeUpMatrix:
    def __init__(self, _model) -> None:
        pass

    def view(self, _ledger):
        return rich_view()


@pytest.fixture(autouse=True)
def matrix(monkeypatch):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)


async def stored(tmp_path):
    """The richer bid's outline (S1 3 Technical, S2 4 Management, S3 Form P Price form), stored; a chat context whose model is never asked."""
    ledger, _view, made = await plain_outline(tmp_path)
    record = store_outline(ledger.bid.paths, {k: v for k, v in made.items() if k != "id"})
    model = plain_bot()
    return ledger, record, ctx_of(ledger, ModelHolder(model)), model


def refusal(result) -> str:
    assert result.event["ok"] is False
    return result.result["error"]


async def call(ctx, **args):
    return await run_tool(ctx, ToolCall("c1", "plan_outline", json.dumps(args)))


async def test_sections_are_given_to_a_person_by_number_in_code_with_no_model_and_no_new_outline(tmp_path):
    ledger, record, ctx, model = await stored(tmp_path)
    got = await use(ctx, "plan_outline", sections=["1", "3"], owner="Morgan Reid")
    assert model.asked == [] and stored_outlines(ledger.bid.paths) == {record["id"]}  # no model call, changed in place
    assert got["changed"] is True and got["marker"] == f"[[outline:{record['id']}]]" and got["unchanged"] == [] and got["warnings"] == []
    assert got["set"] == [{"number": 1, "key": "S1", "title": "3 Technical", "was": {"owner": ""}, "now": {"owner": "Morgan Reid"}},
                          {"number": 3, "key": "S3", "title": "Form P Price form", "was": {"owner": ""}, "now": {"owner": "Morgan Reid"}}]
    assert got["no_owner"] == 1 and got["no_reviewer"] == 3 and got["owners"] == {"whole": "", "sending": ""}
    assert "undo" in got["said"] and [p["owner"] for p in stored_outline(ledger.bid.paths, record["id"])["parts"]] == ["Morgan Reid", "", "Morgan Reid"]


async def test_reviewer_pages_due_and_status_are_set_together_by_key_and_the_group_owners_by_name(tmp_path):
    ledger, record, ctx, _ = await stored(tmp_path)
    got = await use(ctx, "plan_outline", sections=["S2"], reviewer="Jordan Lee", pages=6, due="2026-05-30", status="Writing")
    assert got["set"][0]["now"] == {"reviewer": "Jordan Lee", "budget": "6", "due": "2026-05-30", "status": "Writing"}
    await use(ctx, "plan_outline", sections=["whole", "sending"], owner="Ali Khan")
    part = stored_outline(ledger.bid.paths, record["id"])["parts"][1]
    assert (part["reviewer"], part["budget"], part["due"], part["status"]) == ("Jordan Lee", "6", "2026-05-30", "Writing")
    assert stored_outline(ledger.bid.paths, record["id"])["owners"] == {"whole": "Ali Khan", "sending": "Ali Khan"}


async def test_undo_is_the_earlier_values_set_back_and_a_value_already_there_changes_nothing(tmp_path):
    ledger, record, ctx, _ = await stored(tmp_path)
    await use(ctx, "plan_outline", sections=["2"], owner="Morgan Reid", pages=4)
    got = await use(ctx, "plan_outline", sections=["2", "3"], owner="Sam Fox", pages=4)
    assert got["set"] == [{"number": 2, "key": "S2", "title": "4 Management", "was": {"owner": "Morgan Reid"}, "now": {"owner": "Sam Fox"}},
                          {"number": 3, "key": "S3", "title": "Form P Price form", "was": {"owner": "", "budget": ""}, "now": {"owner": "Sam Fox", "budget": "4"}}]
    await use(ctx, "plan_outline", sections=["2"], owner="Morgan Reid")  # undo, section by section, with the earlier values
    await use(ctx, "plan_outline", sections=["3"], owner="", pages="")
    parts = stored_outline(ledger.bid.paths, record["id"])["parts"]
    assert [(p["owner"], p["budget"]) for p in parts] == [("", ""), ("Morgan Reid", "4"), ("", "")]
    again = await use(ctx, "plan_outline", sections=["2"], owner="Morgan Reid")
    assert again["changed"] is False and "nothing was changed" in again["said"] and again["marker"]


async def test_the_same_person_as_owner_and_reviewer_is_set_and_warned_about(tmp_path):
    _, _, ctx, _ = await stored(tmp_path)
    await use(ctx, "plan_outline", sections=["1"], owner="Jordan Lee")
    got = await use(ctx, "plan_outline", sections=["1", "2"], reviewer="jordan lee")
    assert [c["number"] for c in got["set"]] == [1, 2]
    assert got["warnings"] == ["Section 1 3 Technical now has Jordan Lee as owner and reviewer: the customer may want a different reviewer"]


@pytest.mark.parametrize("args, message", [
    ({"sections": ["14"], "owner": "A"}, "sections: there is no section number 14; the outline has 3, numbered 1 to 3 (number. key title): "
                                         "1. S1 3 Technical; 2. S2 4 Management; 3. S3 Form P Price form"),
    ({"sections": ["0"], "owner": "A"}, "sections: there is no section number 0"),
    ({"sections": ["11-13"], "owner": "A"}, "sections: '11-13' is neither a section number nor a key"),
    ({"sections": ["Pricing"], "owner": "A"}, "sections: 'Pricing' is neither a section number nor a key"),
    ({"sections": ["1", "S1"], "owner": "A"}, "a section is listed twice: S1"),
    ({"sections": ["1"]}, "set: give at least one field to set (owner, reviewer, budget, due, status)"),
    ({"sections": ["1"], "due": "30 May"}, "due: '30 May' is not a date; send YYYY-MM-DD (for example 2026-05-30), or empty to clear it"),
    ({"sections": ["1"], "pages": "six"}, "budget: 'six' is not a number of pages"),
    ({"sections": ["1"], "status": "Finished"}, "status: 'Finished' is not a status; send one of Not started, Writing, In review, Done"),
    ({"sections": ["1"], "owner": "x" * 81}, "owner: the name is 81 characters; send a name of at most 80"),
    ({"sections": ["whole"], "owner": "A", "status": "Done"}, "whole: only the owner is set there; status can be set on a section"),
    ({"sections": ["1"], "owner": "A", "colour": "red"}, "unknown argument colour"),
    ({"owner": "A"}, "sections"),
    ({"sections": [], "owner": "A"}, "sections"),
])
async def test_each_wrong_call_is_refused_with_what_is_wrong_and_nothing_changes(tmp_path, args, message):
    ledger, record, ctx, model = await stored(tmp_path)
    assert message in refusal(await call(ctx, **args))
    assert stored_outline(ledger.bid.paths, record["id"]) == record and model.asked == []


async def test_one_wrong_section_stops_the_good_ones_too(tmp_path):
    ledger, record, ctx, _ = await stored(tmp_path)
    assert "no section number 9" in refusal(await call(ctx, sections=["1", "9"], owner="Morgan Reid"))
    assert stored_outline(ledger.bid.paths, record["id"]) == record


async def test_with_no_outline_the_tool_says_to_make_one(tmp_path):
    ledger, _view, _made = await plain_outline(tmp_path)
    ctx = ctx_of(ledger, ModelHolder(plain_bot()))
    assert "no outline has been made for this bid" in refusal(await call(ctx, sections=["1"], owner="A"))


async def test_get_outline_tells_each_section_s_fields_and_how_many_have_no_owner_or_reviewer(tmp_path):
    _, record, ctx, _ = await stored(tmp_path)
    await use(ctx, "plan_outline", sections=["1"], owner="Morgan Reid", reviewer="Jordan Lee", pages=6, due="2026-05-30", status="In review")
    await use(ctx, "plan_outline", sections=["sending"], owner="Ali Khan")
    told = await use(ctx, "get_outline")
    assert [(p["number"], p["owner"], p["reviewer"], p["budget"], p["due"], p["status"]) for p in told["parts"]] == [
        (1, "Morgan Reid", "Jordan Lee", "6", "2026-05-30", "In review"), (2, "", "", "", "", "Not started"), (3, "", "", "", "", "Not started")]
    assert (told["no_owner"], told["no_reviewer"], told["owners"]) == (2, 2, {"whole": "", "sending": "Ali Khan"})
    one = await use(ctx, "get_outline", part="S1")
    assert (one["owner"], one["reviewer"], one["budget"], one["due"], one["status"]) == ("Morgan Reid", "Jordan Lee", "6", "2026-05-30", "In review")
    assert text(one, "outline_id") == record["id"]


async def test_the_outline_made_again_is_handed_the_planning_of_the_latest(tmp_path, monkeypatch):
    ledger, _, ctx, _ = await stored(tmp_path)
    await use(ctx, "plan_outline", sections=["1"], owner="Morgan Reid")
    seen: list = []

    async def making(_client, _ledger, _view, *, about, watch=None, instructions=(), planning=None):
        seen.append(planning)
        raise RuntimeError("stop")

    monkeypatch.setattr("fact_extractor.chat.tools_outline.make_outline", making)
    with pytest.raises(RuntimeError):
        await use(ctx, "outline", new=True)
    assert seen == [{"parts": {"3 Technical": {"owner": "Morgan Reid"}}, "owners": {}}]


def test_the_tool_is_a_change_of_outlines_that_is_not_a_read_and_its_text_states_the_contract():
    assert "plan_outline" not in READ_TOOLS and BY_NAME["plan_outline"].changes == ("outlines",)
    words = tooltext.PLAN_OUTLINE
    for needed in ("no model call", "YYYY-MM-DD", "0 to 9999", "Not started, Writing, In review or Done", "whole or sending", "the was values", "same person"):
        assert needed in words
    assert "edit_outline" in words and "plan_outline" in tooltext.EDIT_OUTLINE
