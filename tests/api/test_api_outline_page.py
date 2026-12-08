"""The outline page's route: the bid's latest outline in full, with whether the bid changed since it was made and whether it can be
changed or answered. No model is called."""

import json

import pytest
from apikit import client, create_app, make_services, settings_for

from fact_extractor.api.wire import OutlineOut, OutlinePageOut
from fact_extractor.bid.manifest import Bid
from fact_extractor.matrix import MatrixService
from fact_extractor.outline import fingerprint, gather
from fact_extractor.outline.stored import close_question, store_outline
from fact_extractor.store import Layout

BID = "/api/bids/b1"
UNITS = [{"id": "p1.1", "kind": "heading", "section": "1. Approach", "page": 1, "text": "1. Technical approach"},
         {"id": "p1.2", "kind": "paragraph", "section": "1. Approach", "page": 1, "text": "Describe how the help desk is run."}]


def part(key: str, title: str, kind: str, **kw) -> dict:
    return {"key": key, "title": title, "kind": kind, "proposed": False, "limit": "", "from": [], "group": "", "buyer_words": "", "purpose": "",
            "tables": [], "returned_as": [], "returned_purpose": [], "items": [], "also": [], "criteria": [], "rules": [], "plan": None,
            "plan_faults": [], "guidance": [], **kw}


def item(label: str, text: str, places: list[str], *, lst: str = "requirement", where: str = "in_parts", **kw) -> dict:
    return {"label": label, "key": f"row:{label.lower()}", "list": lst, "text": text, "fact_ids": [], "heading": "", "places": places,
            "main": places[0] if places else "", "status": "", "reason": "", "where": where, "same_as": "", **kw}


def instruction(iid: str, words: str, state: str, **kw) -> dict:
    return {"id": iid, "source": "words", "words": words, "at": "2026-12-05T09:00:00+00:00", "state": state, "reason": "", "did": [],
            "guidance": [], "withdrawn_at": "", **kw}


PLAN = {"what_it_is": "How the help desk is run, day to day",
        "items": [{"label": "R1", "say": "Give the hours and the phone line", "nothing_to_write": False},
                  {"label": "G1", "say": "", "nothing_to_write": True}],
        "must_show": [{"text": "The help desk hours", "labels": ["R1"]}], "risks": ["The hours may be read as calendar days"],
        "split": {"decision": "split", "reason": "two topics", "at_part_level": ["G1"],
                  "subsections": [{"title": "Help desk", "proposed": True, "labels": ["R1"]}]}}
QUESTION = {"finding": "M1-c0ffee", "question": "Should the help desk price be answered in the pricing schedule only?",
            "found": "The technical part and the pricing schedule both ask for it.",
            "buyer_words": [{"words": "Price the help desk.", "found_in": "doc:p1.2"}], "why_open": "Neither line says which part answers it.",
            "reason": "r", "options": [{"key": "1", "text": "Only in the pricing schedule", "change": {"tool": "remove_place", "labels": ["R2"], "from": "S1"},
                                        "did": "Removed R2 from S1"},
                                       {"key": "2", "text": "Keep it in both", "change": None, "did": ""}]}
CLOSED = {**QUESTION, "finding": "M2-beef00", "question": "Is the help desk part of the technical volume?",
          "options": [{"key": "1", "text": "Yes, keep it there", "change": None, "did": ""}]}
RECORD = {
    "version": 2, "about": "the whole response", "created": "2026-12-06T10:00:00+00:00", "built_from": "", "model": "m",
    "due": {"value": "14 April 2027 at noon", "source": "team", "doc": "", "set_on": "2026-12-01"},
    "parts": [part("S1", "1 Technical approach", "section", group="V1", limit="12 pages", purpose="Shows how the service is delivered",
                   buyer_words="Describe how the help desk is run.", returned_as=["Volume 1 PDF"], returned_purpose=["The technical volume"],
                   items=["R1", "G1"], also=["R2"], criteria=["C1"], plan=PLAN, guidance=["I1"]),
              part("S2", "Form B Pricing schedule", "form", group="V2", purpose="Prices every line of the service", tables=["T1"], items=["R2"],
                   plan={"what_it_is": "The prices", "items": [{"label": "R2", "say": "A monthly fee", "nothing_to_write": False}],
                         "must_show": [], "risks": [], "split": {"decision": "no split", "reason": "one table", "at_part_level": [], "subsections": []}},
                   plan_faults=["must_show names R9, which is not an item of the part"]),
              part("S3", "Case studies", "section", proposed=True, items=["R3"])],
    "groups": [{"key": "V1", "title": "Volume 1 Technical", "parts": ["S1"]}, {"key": "V2", "title": "Volume 2 Commercial", "parts": ["S2"]}],
    "returned_as": [{"name": "Volume 1 PDF", "purpose": "The technical volume", "parts": ["S1"], "why": "one PDF for each volume"}],
    "items": [item("R1", "Keep a help desk open 8am to 6pm on working days", ["S1"], fact_ids=["f_d1"]),
              item("R2", "Price the help desk as a monthly fee", ["S2", "S1"]),
              item("G1", "Hold a current security certificate", ["S1"], lst="gate", same_as="R5"),
              item("R5", "Hold a current security certificate", ["S1"], same_as="G1"),
              item("R3", "Give two case studies from the last three years", ["S3"]),
              item("R6", "Number every page", ["V1"]),
              item("R7", "Write in plain English", ["whole"]),
              item("C1", "The approach is scored for realism (40 points)", ["S1"], lst="criterion"),
              item("C2", "The whole response is scored for clarity (10 points)", ["whole"], lst="criterion"),
              item("R8", "Deliver two printed copies to the County office", [], where="sending", reason="packaging and delivery"),
              item("R9", "The County may cancel the tender", [], where="left_out", reason="a right of the buyer, not ours to answer"),
              item("R10", "The County will publish the award", [], where="no_response", reason="tells us what the buyer does"),
              item("C3", "Prices are compared across bidders", [], lst="criterion", where="not_criteria", reason="no score is given"),
              item("R11", "Hold insurance of 5 million", [], where="not_placed", reason="no part fits")],
    "questions": [QUESTION, CLOSED], "answers": [{"question": "Where do case studies go?", "answer": "In their own part", "changed": True}],
    "answered_from": "",
    "instructions": [instruction("I1", "in the technical part, lead with the help desk hours", "applied", guidance=["S1"]),
                     instruction("I2", 'asked "Where is the price?", they answered: in the pricing annex', "not applied", source="answer",
                                 reason="the outline has no pricing annex now"),
                     instruction("I3", "drop the case studies part", "withdrawn", withdrawn_at="2026-12-05T11:00:00+00:00"),
                     instruction("I4", "put the case studies last", "applied", did=["Moved S3 (Case studies) to the end"],
                                 calls=[{"tool": "move_part"}], anchors={}, pins=[])],  # fields of a record made during development
    "repair": {"after": {"parts": []}, "findings": [], "changes": []}, "resume": {"structure_source": "buyer"},
    "faults": [], "calls": {}, "markdown": "# Outline\n"}
OLD = {"about": "Bid A", "created": "2026-11-01T10:00:00+00:00", "built_from": "x",
       "parts": [{"key": "S1", "title": "Service", "kind": "section", "proposed": False, "returned_as": [], "items": ["R1"], "rules": [],
                  "plan": {"summary": "an older plan shape"}}],
       "items": [{"label": "R1", "list": "requirement", "text": "Keep a help desk", "fact_ids": [], "places": ["S1"]}],
       "questions": [], "answers": [], "repair": None, "faults": [], "markdown": "# Old\n"}


def now_fingerprint(root) -> str:
    services = make_services(root)
    bid = Bid(Layout(root), "b1")
    ledger = services.ledgers.of(bid)
    view = MatrixService(services.summaries.model).view(ledger)
    return fingerprint(gather(bid, ledger, view), view)


@pytest.fixture
def units(root):
    path = Bid(Layout(root), "b1").layout.result("doc", "r1").units
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(UNITS), encoding="utf-8")
    return root


def store(root, record: dict) -> str:
    return store_outline(Bid(Layout(root), "b1").paths, record)["id"]


async def page(root) -> tuple[int, dict]:
    async with client(create_app(settings_for(root), make_services(root))) as c:
        got = await c.get(f"{BID}/outline")
    return got.status_code, got.json()


async def test_the_page_shows_the_latest_outline_with_every_section(units):
    store(units, {**OLD, "created": "2026-11-01T10:00:00+00:00"})  # an older outline: not the one shown
    oid = store(units, {**RECORD, "built_from": now_fingerprint(units)})
    close_question(Bid(Layout(units), "b1").paths, oid, {"finding": "M2-beef00", "option": "1", "answer": "Yes, keep it there"})
    status, body = await page(units)
    assert status == 200
    view = OutlinePageOut.model_validate(body)
    assert (view.id, view.version, view.stale, view.editable, view.answerable) == (oid, 2, False, "", True)
    assert view.due is not None and (view.due.value, view.due.source, view.due.set_on) == ("14 April 2027 at noon", "team", "2026-12-01")
    assert [(p.key, p.group, p.proposed) for p in view.parts] == [("S1", "V1", False), ("S2", "V2", False), ("S3", "", True)]
    s1, s2, _ = view.parts
    assert (s1.limit, s1.purpose, s1.buyer_words) == ("12 pages", "Shows how the service is delivered", "Describe how the help desk is run.")
    assert [(f.name, f.purpose, f.parts, f.why) for f in s1.returned_as] == [("Volume 1 PDF", "The technical volume", ["S1"], "one PDF for each volume")]
    assert [(x.label, x.say, x.nothing_to_write, x.conflicts) for x in s1.items] == [
        ("R1", "Give the hours and the phone line", False, ["q:f_q1"]), ("G1", "", True, [])]
    assert s1.items[1].same_as == "R5"  # the gate stands for its twin
    assert [(x.label, x.fact_ids) for x in s1.items] == [("R1", ["f_d1"]), ("G1", [])]  # the facts each item's label links to
    assert [(x.label, x.main) for x in s1.also] == [("R2", "S2")]  # where it is answered in full
    assert [(x.label, x.list) for x in s1.criteria] == [("C1", "criterion")]
    assert s1.plan is not None and s1.plan.what_it_is == "How the help desk is run, day to day"
    assert [(m.text, m.labels) for m in s1.plan.must_show] == [("The help desk hours", ["R1"])]
    assert (s1.plan.split.decision, s1.plan.split.at_part_level, [(s.title, s.labels) for s in s1.plan.split.subsections]) == (
        "split", ["G1"], [("Help desk", ["R1"])])
    assert [(g.id, g.words) for g in s1.guidance] == [("I1", "in the technical part, lead with the help desk hours")]
    assert (s2.kind, s2.purpose, s2.tables, s2.plan_faults) == ("form", "Prices every line of the service", ["T1"],
                                                                ["must_show names R9, which is not an item of the part"])
    assert [(g.key, g.parts, [r.label for r in g.rules]) for g in view.groups] == [("V1", ["S1"], ["R6"]), ("V2", ["S2"], [])]
    assert ([x.label for x in view.whole], [x.label for x in view.whole_criteria]) == (["R7"], ["C2"])
    assert [(x.label, x.reason) for x in view.sending] == [("R8", "packaging and delivery")]
    assert [[x.label for x in got] for got in (view.left_out, view.no_response, view.not_criteria, view.not_placed)] == [["R9"], ["R10"], ["C3"], ["R11"]]
    assert [q.finding for q in view.questions] == ["M1-c0ffee"]
    assert [(a.answer, a.changed) for a in view.answers] == [("In their own part", True), ("Yes, keep it there", False)]
    assert [(k.id, k.labels, k.parts, k.internal) for k in view.conflicts] == [("q:f_q1", ["R1"], ["S1"], False)]
    assert (view.counts.items, view.counts.sending, view.counts.left_out, view.counts.not_placed) == (10, 1, 1, 1)


async def test_the_instructions_are_shown_with_their_outcome_and_the_parts_they_guide(units):
    store(units, {**RECORD, "built_from": now_fingerprint(units)})
    view = OutlinePageOut.model_validate((await page(units))[1])
    assert [(i.id, i.source, i.state, i.reason, i.guidance) for i in view.instructions] == [
        ("I1", "words", "applied", "", ["S1"]),
        ("I2", "answer", "not applied", "the outline has no pricing annex now", []),
        ("I3", "words", "withdrawn", "", []),
        ("I4", "words", "applied", "", [])]
    assert view.instructions[3].did == ["Moved S3 (Case studies) to the end"]


async def test_no_outline_is_a_404_that_says_so(units):
    assert await page(units) == (404, {"detail": "no outline has been made for this bid"})


async def test_a_change_to_a_fact_makes_the_outline_stale_and_it_can_then_be_neither_changed_nor_answered(units):
    oid = store(units, {**RECORD, "built_from": now_fingerprint(units)})
    async with client(create_app(settings_for(units), make_services(units))) as c:
        before = OutlinePageOut.model_validate((await c.get(f"{BID}/outline")).json())
        assert (before.stale, before.editable, before.answerable) == (False, "", True)
        assert (await c.patch(f"{BID}/facts/f_s1", json={"text": "Submit by courier", "reason": "the buyer said so"})).status_code == 200
        after = OutlinePageOut.model_validate((await c.get(f"{BID}/outline")).json())
    assert (after.id, after.stale, after.answerable) == (oid, True, False)
    assert after.editable == (f"the bid changed since outline {oid} was made: make the outline again (the customer's instructions are "
                              "applied again), then change it")


async def test_an_outline_made_before_it_could_be_changed_says_so_and_reads_with_defaults(units):
    oid = store(units, OLD)
    status, body = await page(units)
    assert status == 200
    view = OutlinePageOut.model_validate(body)
    assert (view.version, view.answerable, view.due, view.instructions) == (1, False, None, [])
    assert view.editable == f"outline {oid} was made before it could be changed in words: make the outline again"  # it wins over stale
    [s1] = view.parts
    assert (s1.purpose, s1.also, s1.criteria, s1.guidance, s1.returned_as) == ("", [], [], [], [])
    assert s1.plan is not None and (s1.plan.what_it_is, s1.plan.must_show, s1.plan.split.decision) == ("", [], "")
    assert [(x.label, x.list, x.say) for x in s1.items] == [("R1", "requirement", "")]


async def test_the_card_says_whether_it_is_the_latest_and_a_replaced_one_cannot_be_answered(units):
    older = store(units, {**RECORD, "created": "2026-12-05T10:00:00+00:00"})
    newer = store(units, {**RECORD, "answered_from": older})
    async with client(create_app(settings_for(units), make_services(units))) as c:
        old_card = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{older}")).json())
        new_card = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{newer}")).json())
        shown = OutlinePageOut.model_validate((await c.get(f"{BID}/outline")).json())
    assert (old_card.latest, old_card.answerable, new_card.latest, new_card.answerable, shown.id) == (False, False, True, True, newer)
    assert [(i.id, i.state, i.guidance) for i in new_card.instructions][:2] == [("I1", "applied", ["S1"]), ("I2", "not applied", [])]


async def test_clearing_removes_every_outline_and_its_closed_questions_so_the_page_and_the_cards_show_none(units):
    store(units, {**OLD, "created": "2026-11-01T10:00:00+00:00"})
    oid = store(units, {**RECORD, "built_from": now_fingerprint(units)})
    paths = Bid(Layout(units), "b1").paths
    close_question(paths, oid, {"finding": "M2-beef00", "option": "1", "answer": "Yes, keep it there"})
    (paths.outlines / "notes.txt").write_text("not an outline", encoding="utf-8")  # anything else in the folder is left alone
    assert (await page(units))[0] == 200
    async with client(create_app(settings_for(units), make_services(units))) as c:
        cleared = await c.delete(f"{BID}/outline")
        card = await c.get(f"{BID}/chat/outlines/{oid}")
    assert (cleared.status_code, cleared.content) == (204, b"")
    assert await page(units) == (404, {"detail": "no outline has been made for this bid"})
    assert card.status_code == 404 and card.json() == {"detail": f"no outline {oid}"}  # an earlier chat message's card says it is gone
    assert sorted(f.name for f in paths.outlines.iterdir()) == ["notes.txt"]


async def test_clearing_twice_or_with_nothing_stored_is_204_and_an_unknown_bid_is_404(units):
    store(units, {**RECORD, "built_from": now_fingerprint(units)})
    async with client(create_app(settings_for(units), make_services(units))) as c:
        first, second = await c.delete(f"{BID}/outline"), await c.delete(f"{BID}/outline")
        unknown = await c.delete("/api/bids/no-such-bid/outline")
    assert (first.status_code, second.status_code, unknown.status_code) == (204, 204, 404)
    assert await page(units) == (404, {"detail": "no outline has been made for this bid"})
