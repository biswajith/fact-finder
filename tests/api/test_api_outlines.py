"""The two routes of one stored outline: the outline as the chat's card shows it, and its Markdown as a download, each with the open
conflicts that hold an item of it, looked up when it is read. No model is called."""

from apikit import bid_with_pdf, client, create_app, make_services, settings_for
from ledger_kit import MORE, cite, fact

from fact_extractor.api.wire import OutlineOut
from fact_extractor.bid.manifest import Bid
from fact_extractor.outline.stored import close_question, store_outline
from fact_extractor.store import Layout

BID = "/api/bids/b1"
ZERO = {"total": 0, "in_parts": 0, "group": 0, "whole": 0, "left_out": 0, "no_response": 0, "sending": 0, "not_criteria": 0, "not_placed": 0}


def part(key: str, title: str, kind: str, **kw) -> dict:
    return {"key": key, "title": title, "kind": kind, "proposed": False, "limit": "", "from": [], "group": "", "buyer_words": "", "purpose": "",
            "tables": [], "returned_as": [], "returned_purpose": [], "items": [], "also": [], "criteria": [], "rules": [], "plan": None,
            "plan_faults": [], **kw}


def item(label: str, fact_ids: list[str], places: list[str]) -> dict:
    return {"label": label, "key": label, "list": "requirement", "text": f"Text of {label}", "fact_ids": fact_ids, "heading": "", "places": places,
            "main": places[0] if places else "", "status": "", "reason": "", "where": "in_parts", "same_as": ""}


QUESTION = {"finding": "M1-a1b2c3", "question": "Should the support hours be answered in the price form?",
            "found": "The service part and the price form both ask for the support hours.",
            "buyer_words": [{"words": "Vendor shall give support.", "found_in": "doc:p3.1"}, {"words": "Bids are due March 3.", "found_in": "doc:p1.2"}],
            "why_open": "Neither line says which part answers the support hours in full.", "reason": "the documents read both ways",
            "options": [{"key": "1", "text": "Answer the support hours in the price form", "change": {"tool": "add_place", "labels": ["R2"], "to": "S2"},
                         "did": "Also mentioned 1 item(s) (R2) at S2 (Price)"},
                        {"key": "2", "text": "Keep the support hours in the service part", "change": None, "did": ""}]}
RECORD = {
    "version": 2, "about": "Bid A", "created": "2026-12-06T10:00:00+00:00", "built_from": "x", "model": "m",
    "parts": [part("S1", "Service", "section", returned_as=["PDF"], items=["R1", "R2", "R3"], criteria=["C1"]),
              part("S2", "Price", "form", proposed=True, purpose="Prices every line", also=["R1"])],
    "groups": [], "items": [item("R1", ["f_d1"], ["S1", "S2"]), item("R2", ["f_r1"], ["S1"]), item("R3", [], ["S1"]), item("C1", ["f_b1"], ["S1"]) | {"list": "criterion", "main": ""}],
    "totals": {"requirement": {**ZERO, "total": 5, "left_out": 1, "sending": 2, "not_placed": 2}, "criterion": {**ZERO, "total": 2, "not_placed": 1},
               "gate": {k: v for k, v in ZERO.items() if k != "sending"}},  # a gate counted before there was "sending"
    "questions": [QUESTION], "answers": [], "answered_from": "",
    "repair": {"after": {"parts": []}, "findings": [], "changes": [{"a": 1}, {"a": 2}]}, "resume": {"structure_source": "buyer"},
    "faults": [{"step": "plan", "fault": "bad"}], "calls": {}, "markdown": "# Outline\n\nText\n"}
OLD = {k: v for k, v in RECORD.items() if k != "version"} | {
    "parts": [{"key": "S1", "title": "Service", "kind": "section", "proposed": False, "returned_as": [], "items": ["R1"], "rules": [], "plan": None}],
    "items": [{"label": "R1", "list": "requirement", "text": "Text of R1", "fact_ids": ["f_d1"], "places": ["S1"]}],
    "questions": [{"finding": "M1-old000", "question": "Where does the form go?", "kind": "part", "reason": "r",
                   "options": [{"key": "S1", "label": "S1 Service"}, {"key": "S2", "label": "S2 Price"}]}]}
CALL = {**fact("f_c1", "D", "Bids due March 9, the buyer said on the call", [cite("p1.1", 1, "Bids are due March 9.", "Call")],
               status="conflict", conflicts=["f_q2"]), "level": 2}
SAID = fact("f_q2", "Q", "The call moves the due date to March 9", [cite("p1.1", 1, "Bids are due March 9.", "Call")])


def stored(root, record: dict = RECORD) -> str:
    return store_outline(Bid(Layout(root), "b1").paths, record)["id"]


async def test_an_outline_is_served_as_the_page_shows_it_and_as_a_markdown_download(root):
    oid = stored(root)
    async with client(create_app(settings_for(root), make_services(root))) as c:
        got = await c.get(f"{BID}/chat/outlines/{oid}")
        assert got.status_code == 200
        view = OutlineOut.model_validate(got.json())
        assert (view.id, view.about, view.created, view.changes, view.faults, view.answerable) == (oid, "Bid A", RECORD["created"], 2, 1, True)
        assert (view.latest, view.instructions) == (True, [])  # an outline stored before instructions has none
        assert [(p.key, p.title, p.kind, p.proposed, p.returned_as, p.items, p.mentioned, p.criteria) for p in view.parts] == [
            ("S1", "Service", "section", False, ["PDF"], 3, 0, 1), ("S2", "Price", "form", True, [], 0, 1, 0)]
        assert (view.counts.items, view.counts.left_out, view.counts.sending, view.counts.not_placed) == (3, 0, 0, 0)  # C1 is no item
        file = await c.get(f"{BID}/chat/outlines/{oid}/outline.md")
        assert file.status_code == 200 and file.headers["content-type"] == "text/markdown; charset=utf-8"
        assert file.headers["content-disposition"] == 'attachment; filename="outline.md"'
        for suffix in ("", "/outline.md"):
            assert (await c.get(f"{BID}/chat/outlines/o_9999999999{suffix}")).status_code == 404
            assert (await c.get(f"{BID}/chat/outlines/..%2Fmanifest{suffix}")).status_code == 404


async def test_the_counts_take_a_twin_once_and_leave_out_evaluation_statements(root):
    def at(label: str, lst: str, where: str, same_as: str = "") -> dict:
        return item(label, [f"f_{label.lower()}"], []) | {"list": lst, "where": where, "same_as": same_as}

    oid = stored(root, RECORD | {"items": [
        at("R1", "requirement", "in_parts"), at("R2", "requirement", "left_out"), at("R3", "requirement", "sending"),
        at("R4", "requirement", "not_placed"), at("R5", "requirement", "sending", same_as="G1"), at("G1", "gate", "sending", same_as="R5"),
        at("G2", "gate", "whole"), at("C1", "criterion", "not_criteria"), at("C2", "criterion", "not_placed")]})
    async with client(create_app(settings_for(root), make_services(root))) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())
    assert (view.counts.items, view.counts.left_out, view.counts.sending, view.counts.not_placed) == (6, 1, 2, 1)


async def test_a_question_is_shown_with_what_was_found_the_buyers_words_why_it_is_open_and_what_each_option_does(root):
    oid = stored(root)
    async with client(create_app(settings_for(root), make_services(root))) as c:
        [q] = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json()).questions
    assert (q.finding, q.question, q.found, q.why_open) == ("M1-a1b2c3", QUESTION["question"], QUESTION["found"], QUESTION["why_open"])
    assert q.buyer_words == ["Vendor shall give support.", "Bids are due March 3."]
    assert [(o.key, o.label, o.changes, o.did) for o in q.options] == [
        ("1", "Answer the support hours in the price form", True, "Also mentioned 1 item(s) (R2) at S2 (Price)"),
        ("2", "Keep the support hours in the service part", False, "")]


async def test_a_question_answered_with_no_change_is_shown_among_the_answers_and_no_longer_open(root):
    oid = stored(root)
    close_question(Bid(Layout(root), "b1").paths, oid, {"finding": "M1-a1b2c3", "option": "2", "answer": "Keep the support hours in the service part"})
    async with client(create_app(settings_for(root), make_services(root))) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())
    assert view.questions == [] and view.answerable is True
    assert [(a.question, a.answer, a.changed) for a in view.answers] == [(QUESTION["question"], "Keep the support hours in the service part", False)]


async def test_an_open_conflict_holding_an_item_is_linked_and_a_resolved_one_drops_its_link_with_no_new_outline(root):
    oid = stored(root)
    async with client(create_app(settings_for(root), make_services(root))) as c:
        async def view():
            return OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())

        [link] = (await view()).conflicts  # R1 states f_d1, one of the due dates of q:f_q1; it is answered in S1 and mentioned in S2
        assert (link.id, link.title, link.internal, link.labels, link.parts) == ("q:f_q1", "Due date is given twice", False, ["R1"], ["S1", "S2"])
        file = (await c.get(f"{BID}/chat/outlines/{oid}/outline.md")).text
        assert file == "# Outline\n\nText\n\n## Open conflicts\n\n- R1 (S1, S2): in an open conflict: Due date is given twice (q:f_q1)\n"
        assert (await c.post(f"{BID}/conflicts/q:f_q1/answer", json={"options": [1]})).status_code == 200
        assert (await view()).conflicts == [] and (await view()).id == oid
        assert (await c.get(f"{BID}/chat/outlines/{oid}/outline.md")).text == "# Outline\n\nText\n"
        assert len(list(Bid(Layout(root), "b1").paths.outlines.glob("o_*.json"))) == 1  # the outline was not made again


async def test_the_download_names_a_conflict_from_our_own_records_by_its_id_only(tmp_path):
    bid_with_pdf(tmp_path, facts=[*MORE, CALL, SAID])
    root = tmp_path / "runs"
    oid = stored(root, {**RECORD, "items": [*RECORD["items"][:3], item("C1", ["f_c1"], ["S1"])]})
    async with client(create_app(settings_for(root), make_services(root))) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())
        file = (await c.get(f"{BID}/chat/outlines/{oid}/outline.md")).text
    assert [(k.id, k.internal, k.labels) for k in view.conflicts] == [("q:f_q1", False, ["R1"]), ("q:f_q2", True, ["C1"])]
    assert file.endswith("- R1 (S1, S2): in an open conflict: Due date is given twice (q:f_q1)\n- C1 (S1): in an open conflict (q:f_q2)\n")
    assert "call" not in file and "March 9" not in file and SAID["text"] not in file


async def test_an_outline_made_before_questions_carried_their_changes_is_shown_but_cannot_be_answered(root):
    oid = stored(root, OLD)
    app = create_app(settings_for(root, compose_effort=None), make_services(root))
    async with client(app) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())
        assert view.answerable is False and [(p.key, p.items, p.mentioned, p.criteria) for p in view.parts] == [("S1", 1, 0, 0)]
        assert [(q.finding, q.found, q.buyer_words, q.why_open) for q in view.questions] == [("M1-old000", "", [], "")]
        assert [(o.key, o.label, o.changes, o.did) for o in view.questions[0].options] == [("S1", "S1 Service", False, ""), ("S2", "S2 Price", False, "")]
        assert [(k.id, k.labels, k.parts) for k in view.conflicts] == [("q:f_q1", ["R1"], ["S1"])]
        click = {"message": "Price", "outline_choice": {"outline_id": oid, "finding": "M1-old000", "option": "S2"}}
        r = await c.post(f"{BID}/chat", json=click)
        assert r.status_code == 400 and r.json()["detail"] == f"outline {oid} was made before questions carried their changes: make the outline again"
        assert (await c.get(f"{BID}/chat")).json() == []


async def test_an_outline_with_no_repair_has_no_changes(root):
    oid = stored(root, {**RECORD, "repair": None, "questions": [], "faults": []})
    async with client(create_app(settings_for(root), make_services(root))) as c:
        view = OutlineOut.model_validate((await c.get(f"{BID}/chat/outlines/{oid}")).json())
    assert (view.changes, view.faults, view.questions, view.answerable) == (0, 0, [], False)
