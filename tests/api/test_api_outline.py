"""The two outline routes: the stored outline as the page shows it, and its Markdown as a download. No model is called."""

from apikit import client, create_app, make_services, settings_for

from fact_extractor.api.wire import OutlineOut
from fact_extractor.bid.manifest import Bid
from fact_extractor.outline.stored import store_outline
from fact_extractor.store import Layout

BID = "/api/bids/b1"
ZERO = {"total": 0, "in_parts": 0, "group": 0, "whole": 0, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}
RECORD = {
    "about": "Bid A", "created": "2026-12-06T10:00:00+00:00", "built_from": "x", "model": "m",
    "parts": [
        {"key": "S1", "title": "Technical", "kind": "section", "proposed": False, "limit": "", "group": "", "buyer_words": "",
         "returned_as": ["PDF"], "items": ["R1", "R2", "R3"], "rules": [], "plan": None, "plan_faults": []},
        {"key": "S2", "title": "Price", "kind": "form", "proposed": True, "limit": "", "group": "", "buyer_words": "",
         "returned_as": [], "items": [], "rules": [], "plan": None, "plan_faults": []}],
    "groups": [], "items": [],
    "totals": {"requirement": {**ZERO, "total": 5, "left_out": 1, "sending": 2, "not_placed": 2}, "criterion": {**ZERO, "total": 2, "not_placed": 1},
               "gate": {k: v for k, v in ZERO.items() if k != "sending"}},  # a gate counted before there was "sending"
    "questions": [{"question": "Where does X go?", "kind": "part", "options": [{"key": "S1", "label": "Technical"},
                                                                              {"key": "S2", "label": "Price"}],
                   "finding": "f", "reason": "r"}],
    "repair": {"changes": [{"a": 1}, {"a": 2}]}, "faults": [{"step": "plan", "fault": "bad"}], "calls": {}, "markdown": "# Outline\n\nText\n"}


async def test_an_outline_is_served_as_the_page_shows_it_and_as_a_markdown_download(root):
    made = store_outline(Bid(Layout(root), "b1").paths, RECORD)
    async with client(create_app(settings_for(root), make_services(root))) as c:
        got = await c.get(f"{BID}/chat/outlines/{made['id']}")
        assert got.status_code == 200
        view = OutlineOut.model_validate(got.json())
        assert (view.id, view.about, view.created, view.changes, view.faults) == (made["id"], "Bid A", RECORD["created"], 2, 1)
        assert [(p.key, p.title, p.kind, p.proposed, p.returned_as, p.items) for p in view.parts] == [
            ("S1", "Technical", "section", False, ["PDF"], 3), ("S2", "Price", "form", True, [], 0)]
        assert [(q.finding, q.question, [(o.key, o.label) for o in q.options]) for q in view.questions] == [
            ("f", "Where does X go?", [("S1", "Technical"), ("S2", "Price")])]
        assert (view.counts.items, view.counts.left_out, view.counts.sending, view.counts.not_placed) == (7, 1, 2, 3)
        file = await c.get(f"{BID}/chat/outlines/{made['id']}/outline.md")
        assert file.status_code == 200 and file.headers["content-type"] == "text/markdown; charset=utf-8"
        assert file.headers["content-disposition"] == 'attachment; filename="outline.md"'
        assert file.text == "# Outline\n\nText\n"
        for suffix in ("", "/outline.md"):
            assert (await c.get(f"{BID}/chat/outlines/o_9999999999{suffix}")).status_code == 404
            assert (await c.get(f"{BID}/chat/outlines/..%2Fmanifest{suffix}")).status_code == 404


async def test_an_outline_with_no_repair_has_no_changes(root):
    made = store_outline(Bid(Layout(root), "b1").paths, {**RECORD, "repair": None, "questions": [], "faults": []})
    async with client(create_app(settings_for(root), make_services(root))) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{made['id']}")).json())
    assert (view.changes, view.faults, view.questions) == (0, 0, [])
