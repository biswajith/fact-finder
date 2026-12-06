"""What each part of a buyer's document is for, asked while the document is read (DECISIONS 9.42, 2.23): BLOCKS runs before
LABEL for a buyer's base document only, its answer is kept where the matrix finds it current, a failed call never fails the
reading, and the text every reading call shares has a role line before each block's first unit. A scripted model."""

from __future__ import annotations

import pytest
from bidkit import label_handler, new_bid, put, reader
from conftest import ScriptedClient, task_name

from fact_extractor.bid.stored import stored_of
from fact_extractor.ledger import Ledger
from fact_extractor.matrix import MatrixService, blocks
from fact_extractor.matrix.model import Block, Part
from fact_extractor.matrix.purposes import role_lines
from fact_extractor.read import read_bytes, tag, with_roles

RFP = b"""# 1. Scope

The supplier shall provide support for 40 staff.

# 2. Proposal Format

Your proposal must have the following.

1. Cover letter
2. Approach
3. Training

# Attachment B. Price Form

| Item | Price |
| --- | --- |
| B-1 Licences | 100 |
| B-3 Training | 200 |
"""
NOTES = b"# Deal notes\n\nTheir budget is 90,000 dollars.\n"
BLOCKS = [("p1.h1", "1. Scope", "scope"), ("p1.h2", "2. Proposal Format", "instructions"),
          ("p1.h3", "Attachment B. Price Form", "return form")]
PART = "PART | - | 2. Proposal Format | Cover letter | - | p1.3"


class Both(ScriptedClient):
    """The reading's model and the matrix's, in one list of the calls in the order they were made."""

    def __init__(self, answer, handler=label_handler({"shall provide": "R"})):
        super().__init__(handler)
        self.completions = answer
        self.order: list[str] = []

    async def ask(self, system, user, purpose="", *, effort=None):
        self.order.append("BLOCKS" if system == blocks.SYSTEM else "other")
        return await super().ask(system, user, purpose, effort=effort)

    async def complete(self, request, on_text):
        self.order.append(task_name(request))
        return await super().complete(request, on_text)


def good(system, user):
    return "\n".join([f"BLOCK | {u} | {label} | {kind}" for u, label, kind in BLOCKS] + [PART])


def down(system, user):
    raise RuntimeError("the model is down")


def roles_of(client):
    """The `==` lines of the document text a LABEL call was sent, each with the unit line after it."""
    doc = next(r.document for r in client.requests if task_name(r) == "LABEL").splitlines()
    return [(ln, doc[i + 1].partition("] ")[0].lstrip("[")) for i, ln in enumerate(doc) if ln.startswith("==")]


async def read_with(tmp_path, client, data=RFP, name="RFP.md", playbook="rfp", **fields):
    bid = new_bid(tmp_path)
    d = put(bid, data, name, playbook=playbook, **fields)
    steps = []
    await reader(bid, client, purposes=MatrixService(client).roles, on_step=steps.append).extract(d.no)
    return bid, bid.document(d.no), steps


async def test_blocks_run_once_before_label_for_a_buyers_base_document(tmp_path):
    client = Both(good)
    await read_with(tmp_path, client)
    assert client.order[0] == "BLOCKS" and client.order.count("BLOCKS") == 1 and "LABEL" in client.order[1:]


@pytest.mark.parametrize("playbook, data, name, fields", [
    ("deal-notes", NOTES, "notes.md", {"issue_date": "2026-08-14"}),
    ("qa-addendum", b"# Q&A\n\nQ1. When?\n", "qa.md", {"issue_date": "2026-08-14", "issue_number": 1})])
async def test_notes_or_an_addendum_is_not_asked_what_its_blocks_are_for(tmp_path, playbook, data, name, fields):
    client = Both(good)
    _, doc, steps = await read_with(tmp_path, client, data, name, playbook, **fields)
    assert doc.status == "extracted" and "BLOCKS" not in client.order and all(s.step != "roles" for s in steps)


async def test_the_answer_is_kept_where_the_matrix_finds_it_current(tmp_path):
    client = Both(good)
    bid, doc, steps = await read_with(tmp_path, client)
    assert [(s.step, s.status) for s in steps if s.step == "roles"] == [("roles", "running"), ("roles", "done")]
    kept = MatrixService.stored(bid)["docs"][str(doc.no)]
    assert kept["result"] == doc.result and [b["label"] for b in kept["blocks"]] == [b[1] for b in BLOCKS]
    assert [p["cite"] for p in kept["parts"]] == ["p1.3"]
    svc = MatrixService(client)
    assert [s.status for s in svc.view(Ledger(bid)).docs] == ["read"]
    asked = len(client.asked)
    await svc.draft(Ledger(bid))  # the draft asks for the steps after BLOCKS, not for BLOCKS again
    assert all(system != blocks.SYSTEM for system, _ in client.asked[asked:])
    assert stored_of(bid.layout, doc).report()["roles"] == "3 blocks, 1 parts"


async def test_a_document_read_again_is_asked_again_by_the_matrix(tmp_path):
    client = Both(good)
    bid, doc, _ = await read_with(tmp_path, client)
    await reader(bid, client, purposes=MatrixService(client).roles).extract(doc.no, fresh=True)
    assert MatrixService.stored(bid)["docs"][str(doc.no)]["result"] == bid.document(doc.no).result != doc.result


async def test_a_failed_call_leaves_the_reading_whole_and_is_reported(tmp_path):
    client = Both(down)
    bid, doc, steps = await read_with(tmp_path, client)
    assert doc.status == "extracted" and stored_of(bid.layout, doc).facts()
    failed = [s for s in steps if s.step == "roles" and s.status == "failed"]
    assert len(failed) == 1 and "the model is down" in failed[0].detail
    assert roles_of(client) == [] and "roles" not in stored_of(bid.layout, doc).report()
    assert [s.status for s in MatrixService(client).view(Ledger(bid)).docs] == ["missing"]


async def test_a_role_line_comes_before_the_unit_each_block_starts_at_and_nowhere_else(tmp_path):
    client = Both(good)
    bid, doc, _ = await read_with(tmp_path, client)
    assert roles_of(client) == [("== 1. Scope · scope", "p1.h1"),
                                ("== 2. Proposal Format · instructions · names the proposal's parts", "p1.h2"),
                                ("== Attachment B. Price Form · return form", "p1.h3")]
    shared = {r.document for r in client.requests}
    assert len(shared) == 1  # one text for every call: the cached prefix
    stored = stored_of(bid.layout, doc).tagged()
    assert stored is not None and "==" not in stored.text and list(stored.anchors) == [
        u for u in (ln.partition("] ")[0].lstrip("[") for ln in next(iter(shared)).splitlines()) if u.startswith("p")]


def test_role_lines_name_a_block_and_whether_a_part_cites_it():
    bl = [Block("rfp|1. Scope", 1, "1. [Scope]", "scope", "a", ("a", "b")), Block("rfp|2", 1, "2. Format", "instructions", "c", ("c", "d"))]
    parts = [Part("2. Format", "", "2. Format", "Cover letter", "", 1, "d")]
    assert role_lines(bl, parts) == {"a": "== 1. (Scope) · scope", "c": "== 2. Format · instructions · names the proposal's parts"}
    assert role_lines(bl, []) == {"a": "== 1. (Scope) · scope", "c": "== 2. Format · instructions"}


def test_a_document_with_no_roles_reads_exactly_as_before():
    tagged = tag(read_bytes(RFP, "rfp.md", "d1"))
    assert with_roles(tagged, {}) is tagged
    with_lines = with_roles(tagged, {"p1.h2": "== X · scope"})
    assert with_lines.text.replace("== X · scope\n", "") == tagged.text and with_lines.anchors == tagged.anchors


def test_the_blocks_message_shows_the_layout_before_the_units():
    tagged = tag(read_bytes(RFP, "rfp.md", "d1"))
    layout = blocks.layout_lines([*tagged.anchors.values()])
    assert layout.splitlines() == ["LAYOUT p1.h1 | 1. Scope | 1 sentence",
                                   "LAYOUT p1.h2 | 2. Proposal Format | a list of 3 items, 1 sentence",
                                   "LAYOUT p1.h3 | Attachment B. Price Form | a table of 2 rows"]
    message = blocks.user_message("RFP", tagged.text, layout)
    assert message.index("LAYOUT p1.h1") < message.index("[p1.h1]") and message.startswith("Document: RFP\n\nLAYOUT")
    assert blocks.user_message("RFP", tagged.text) == f"Document: RFP\n\n{tagged.text}"


async def test_the_model_is_sent_the_layout_with_the_document(tmp_path):
    client = Both(good)
    await read_with(tmp_path, client)
    user = client.asked[0][1]
    assert user.startswith("Document: ") and user.count("LAYOUT ") == 3 and user.index("LAYOUT") < user.index("[p1.h1]")


async def test_a_reissue_has_the_role_lines_and_carries_the_votes_of_the_units_that_align(tmp_path):
    client = Both(good)
    bid, old, _ = await read_with(tmp_path, client)
    again = RFP.replace(b"40 staff", b"60 staff")
    new = put(bid, again, "RFP-reissued.md", playbook="reissued-rfp", previous=old.doc_id, issue_date="2026-08-20")
    client.requests.clear()
    await reader(bid, client, purposes=MatrixService(client).roles).extract(new.no)
    assert [line for line, _ in roles_of(client)][1] == "== 2. Proposal Format · instructions · names the proposal's parts"
    asked = [i.strip() for r in client.requests if task_name(r) == "LABEL" for i in r.task.splitlines()[2].split(",")]
    assert set(asked) == {"p1.1"}  # only the changed sentence is labelled again, with the lines in front of it
    assert MatrixService.stored(bid)["docs"][str(new.no)]["result"] == bid.document(new.no).result


async def test_the_chats_contents_page_reads_the_stored_purposes(tmp_path):
    from fact_extractor.chat import contents as CT

    client = Both(good)
    bid, _, _ = await read_with(tmp_path, client)
    ledger = Ledger(bid)
    maps = CT.maps_of(ledger)
    purposes = CT.purposes_of(ledger, maps)
    page = CT.contents_text(maps, {}, purposes)
    assert "2 Proposal Format · p1 · a list of 3 items, 1 sentence · instructions · names the proposal's parts" in page
    assert "Attachment B. Price Form · p1 · a table of 2 rows · return form" in page
    assert CT.purposes_of(Ledger(new_bid(tmp_path / "other")), {}) == {}


async def test_a_document_with_no_headings_has_its_blocks_listed_with_what_the_map_says_they_hold(tmp_path):
    from fact_extractor.chat import contents as CT

    data = b"Return this form with the proposal.\n\n| Item | Price |\n| --- | --- |\n| B-1 Licences | 100 |\n| B-3 Training | 200 |\n"
    ids = [ln.partition("] ")[0].lstrip("[") for ln in tag(read_bytes(data, "form.md", "d1")).text.splitlines()]
    client = Both(lambda system, user: f"BLOCK | {ids[0]} | Return form | instructions\nBLOCK | {ids[1]} | Price rows | return form")
    bid, _, _ = await read_with(tmp_path, client, data, "form.md", "fill-in-template")
    ledger = Ledger(bid)
    page = CT.contents_text(CT.maps_of(ledger), {}, CT.purposes_of(ledger, CT.maps_of(ledger)))
    assert page.splitlines()[-2:] == ["Return form · instructions · 1 sentence", "Price rows · return form · a table of 2 rows"]
