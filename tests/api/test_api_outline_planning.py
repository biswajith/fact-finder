"""The planning route: owner, reviewer, pages, draft due date and status set on many sections of the latest outline at once, in
place and all or nothing; the page and the download read them back. No model is called."""

import json

import pytest
from apikit import client, create_app, make_services, settings_for
from test_api_outline_page import BID, OLD, RECORD, UNITS, store

from fact_extractor.api.wire import OutlinePageOut
from fact_extractor.bid.manifest import Bid
from fact_extractor.outline.stored import stored_outline, stored_outlines
from fact_extractor.store import Layout


@pytest.fixture
def units(root):
    path = Bid(Layout(root), "b1").layout.result("doc", "r1").units
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(UNITS), encoding="utf-8")
    return root


async def post(root, body: dict):
    async with client(create_app(settings_for(root), make_services(root))) as c:
        return await c.post(f"{BID}/outline/planning", json=body)


async def get(root, path: str):
    async with client(create_app(settings_for(root), make_services(root))) as c:
        return await c.get(f"{BID}{path}")


def stored_of(root, oid: str) -> dict:
    found = stored_outline(Bid(Layout(root), "b1").paths, oid)
    assert found is not None
    return found


async def test_fields_are_set_on_many_sections_in_place_and_the_page_comes_back_with_them(units):
    oid = store(units, RECORD)
    got = await post(units, {"parts": ["S1", "S3"], "set": {"owner": "Morgan Reid", "reviewer": "Jordan Lee", "budget": "6",
                                                                           "due": "2026-05-30", "status": "Writing"}})
    assert got.status_code == 200
    view = OutlinePageOut.model_validate(got.json())
    assert [(p.key, p.owner, p.reviewer, p.budget, p.due, p.status) for p in view.parts] == [
        ("S1", "Morgan Reid", "Jordan Lee", "6", "2026-05-30", "Writing"), ("S2", "", "", "", "", "Not started"),
        ("S3", "Morgan Reid", "Jordan Lee", "6", "2026-05-30", "Writing")]
    assert (view.planning.no_owner, view.planning.no_reviewer, view.planning.with_budget, view.planning.with_due) == (1, 1, 2, 2)
    assert stored_outlines(Bid(Layout(units), "b1").paths) == {oid}  # no new outline: changed in place, under the same ID
    assert stored_of(units, oid)["parts"][0]["owner"] == "Morgan Reid"
    again = OutlinePageOut.model_validate((await get(units, "/outline")).json())  # shows after a reload
    assert again.parts[2].reviewer == "Jordan Lee" and again.id == oid


async def test_the_owners_of_the_whole_response_and_of_sending_are_set_and_a_field_is_cleared_by_an_empty_value(units):
    store(units, RECORD)
    await post(units, {"parts": ["whole", "sending"], "set": {"owner": "Ali Khan"}})
    await post(units, {"parts": ["S2"], "set": {"owner": "Morgan Reid", "budget": 3}})
    got = await post(units, {"parts": ["S2"], "set": {"owner": "", "budget": None}})
    view = OutlinePageOut.model_validate(got.json())
    assert (view.owners.whole, view.owners.sending) == ("Ali Khan", "Ali Khan") and (view.parts[1].owner, view.parts[1].budget) == ("", "")


@pytest.mark.parametrize("body, message", [
    ({"parts": ["S1", "S9"], "set": {"owner": "A"}}, "'S9' is not a section of outline"),
    ({"parts": ["S1"], "set": {"due": "30 May"}}, "due: '30 May' is not a date"),
    ({"parts": ["S1"], "set": {"status": "Finished"}}, "status: 'Finished' is not a status"),
    ({"parts": ["S1"], "set": {"budget": "many"}}, "budget: 'many' is not a number of pages"),
    ({"parts": ["S1"], "set": {"owner": "x" * 81}}, "owner: the name is 81 characters"),
    ({"parts": ["S1", "whole"], "set": {"owner": "A", "budget": 2}}, "whole: only the owner is set there; budget can be set on a section"),
    ({"parts": ["S1"], "set": {}}, "set: give at least one field to set"),
    ({"parts": [], "set": {"owner": "A"}}, "parts: give at least one section key"),
    ({"parts": ["S1"], "set": {"colour": "red"}}, "'colour' is not a planning field"),
])
async def test_a_wrong_call_is_a_400_that_says_which_part_is_wrong_and_changes_nothing(units, body, message):
    oid = store(units, RECORD)
    got = await post(units, body)
    assert got.status_code == 400 and message in got.json()["detail"], got.text
    assert all(p["owner"] == "" for p in stored_of(units, oid)["parts"] if "owner" in p)


async def test_one_wrong_value_stops_every_section_of_the_call(units):
    oid = store(units, RECORD)
    got = await post(units, {"parts": ["S1", "S2"], "set": {"owner": "Morgan Reid", "due": "soon"}})
    assert got.status_code == 400 and "owner" not in stored_of(units, oid)["parts"][0]


async def test_with_no_outline_the_route_is_a_404(units):
    assert (await post(units, {"parts": ["S1"], "set": {"owner": "A"}})).status_code == 404


async def test_the_older_record_shows_defaults_and_takes_fields_and_the_download_lists_them(units):
    oid = store(units, OLD)
    view = OutlinePageOut.model_validate((await get(units, "/outline")).json())
    assert (view.parts[0].owner, view.parts[0].status, view.planning.no_owner) == ("", "Not started", 1)
    await post(units, {"parts": ["S1"], "set": {"owner": "Morgan Reid", "due": "2026-05-30"}})
    md = (await get(units, f"/chat/outlines/{oid}/outline.md")).text
    assert "## Planning" in md and "| S1 Service | Morgan Reid | - | - | 2026-05-30 | Not started |" in md
    card = (await get(units, f"/chat/outlines/{oid}")).json()
    assert (card["parts"][0]["owner"], card["parts"][0]["due"], card["owners"]) == ("Morgan Reid", "2026-05-30", {"whole": "", "sending": ""})
