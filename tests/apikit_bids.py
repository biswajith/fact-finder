"""Shared by the bid-route API tests: documents to upload, scripted reading and small models, and helpers that drive a bid
through the routes (upload, confirm, process, wait for the job). No model is called."""

from __future__ import annotations

import asyncio
import json
import re

import pymupdf
from apikit import ScriptedModels, create_app, make_services, settings_for
from conftest import ScriptedClient, task_name

from fact_extractor.ledger import Checker
from fact_extractor.llm import Scripted


def pdf(*paras: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    for n, p in enumerate(paras):
        page.insert_text((72, 72 + 60 * n), p)
    return doc.tobytes()


RFP = pdf("Proposals are due June 10, 2026.", "The vendor must provide 24/7 support.")
ADDENDUM = pdf("The proposal due date is changed to June 24, 2026.")
NOTES = b"# Deal notes\n\nExported 2026-08-14.\n\n## Money\n\nTheir budget is 90,000 dollars.\n\n- Chase the reference.\n"


def gong(*turns: tuple[str, str]) -> bytes:
    return json.dumps({
        "extensive": {"calls": [{"metaData": {"title": "Kickoff", "started": "2026-08-12T10:00:00Z"}, "parties": [
            {"speakerId": "s1", "name": "Dana Pike", "affiliation": "External"},
            {"speakerId": "s2", "name": "Tom Okafor", "affiliation": "Internal"}]}]},
        "transcript": {"callTranscripts": [{"transcript": [
            {"speakerId": sid, "topic": "", "sentences": [{"start": 4000 * n, "text": text}]} for n, (sid, text) in enumerate(turns, 1)]}]},
    }).encode()


CALL = gong(("s1", "The budget is fixed at 90,000 dollars."), ("s2", "We plan a discount on the budget."))


def handler(req):
    """The reading model: label a unit by its first keyword; answer RELATE from the candidates shown."""
    kind = task_name(req)
    if kind in ("LABEL", "STATE"):
        ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
        lines = {ln[1:].partition("] ")[0]: ln.partition("] ")[2] for ln in req.document.splitlines() if ln.startswith("[")}
        rules = {"due": "D", "must": "R", "budget": "BUDGET", "Chase": "ACTION"}
        out = []
        for i in ids:
            label = next((v for k, v in rules.items() if k in lines[i]), "-")
            out.append(f"{i}|{label if kind == 'LABEL' else (lines[i] if label != '-' else '-')}")
        return "\n".join(out) + f"\nEND|{len(ids)}\n"
    if kind == "RELATE":
        found, out = [], []
        for ln in req.task.splitlines():
            if ln.startswith("[d"):
                found.append((ln[1:].partition("] ")[0], ln.partition("] ")[2], []))
            elif ln.startswith("  > ["):
                found[-1][2].append((ln[5:].partition("]")[0], ln.partition("] ")[2]))
        for token, text, cands in found:
            hit = next((c for c, t in cands if "June 10" in t), None)
            out.append(f"{token}|REPLACES|{hit}" if "changed to" in text and hit else f"{token}|NONE|")
        return "\n".join(out) + f"\nEND|{len(out)}\n"
    return "END|0\n"


def small_model(req):
    """The small model at upload: say what a document is, who speaks each line of a call, and which side each person is on."""
    kind = task_name(req)
    if kind == "CLASSIFY":
        if "Exported" in req.document:
            return "deal-notes|-|2026-08-14"
        return "call-transcript|-|2026-08-12" if "speakerId" in req.document else "rfp|-|-"
    return {"WHO": who, "SPEAKERS": sides}[kind](req)


def who(req) -> str:
    """Who speaks each line of the Gong JSON: a `speakerId: sN` line opens that party's turn, and is no one's words itself (like the
    call's title and the attendee lines, which carry `name:`)."""
    names = dict(re.findall(r"speakerId: (s\d); name: ([^;\n]+)", req.document))
    lines = req.document.split("\nLINES\n", 1)[1].splitlines()
    before = req.document.split("\nLINES\n", 1)[0]
    last = (re.findall(r"\] speakerId: (s\d)$", before, re.M) or ["-"])[-1]
    out = []
    for ln in lines:
        i, _, text = ln.partition("] ")
        marker = re.fullmatch(r"speakerId: (s\d)", text)
        if marker:
            last = marker.group(1)
        out.append(f"{i.lstrip('[')}|{'-' if marker or 'name:' in text or last == '-' else names[last]}")
    return "\n".join(out) + f"\nEND|{len(out)}\n"


def sides(req) -> str:
    """Each party's side from the affiliation the call system wrote next to its name."""
    aff = dict(re.findall(r"name: ([^;\n]+); affiliation: (\w+)", req.document))
    people = re.findall(r"^([^|\n]+?) \| ", req.document.split("ATTENDEES", 1)[1].split("\n\n")[0], re.M)[1:]
    out = [f"{p}|{'BUYER' if aff.get(p) == 'External' else 'OURS'}|-|-|affiliation" for p in people]
    return "\n".join(out) + f"\nEND|{len(out)}\n"


def speaker_model(answer):
    """A small model whose answer about sides is `answer`; it says who speaks each line as `small_model` does."""
    return ScriptedClient(lambda r: answer(r) if task_name(r) == "SPEAKERS" else small_model(r))


def fake_checker() -> Checker:
    """The pair check answers 'no' for every pair."""
    return Checker(client=Scripted(probability=0.05))


def make_app(root, *, reader="default", small="default", checker="default", **kw):
    """The app over a bid-less runs folder. `reader` reads documents (None: no key; the default is `handler`), `small` is the small model
    (None: no key; the default is `small_model`)."""
    reader = ScriptedClient(handler) if reader == "default" else reader
    small_client = ScriptedClient(small_model) if small == "default" else small
    models = ScriptedModels(reader, small_client)
    return create_app(settings_for(root), make_services(
        root, models=models, checker=fake_checker() if checker == "default" else checker, **kw))


def keyless_app(root):
    """No key: no reading model and no small model."""
    return make_app(root, reader=None, small=None)


async def upload(c, bid, name, data):
    return await c.post(f"/api/bids/{bid}/documents", params={"name": name}, content=data)


async def wait_job(c, job_id):
    for _ in range(400):
        j = (await c.get(f"/api/jobs/{job_id}")).json()
        if j["status"] != "running":
            return j
        await asyncio.sleep(0.05)
    raise AssertionError("job did not finish")


async def process_bid(c, bid, **body):
    r = await c.post(f"/api/bids/{bid}/process", json={"confirm": True, **body})
    assert r.status_code == 200, r.text
    return await wait_job(c, r.json()["job_id"])


async def ready_bid(c, with_addendum=False):
    """Bid `ulster` with an RFP, deal notes and a call (and an addendum), each confirmed with what processing needs."""
    assert (await c.post("/api/bids", json={"name": "Ulster"})).json()["bid_id"] == "ulster"
    for name, data in (("RFP.pdf", RFP), ("deal.md", NOTES), ("call.json", CALL), *((("ADD1.pdf", ADDENDUM),) if with_addendum else ())):
        assert (await upload(c, "ulster", name, data)).status_code == 200
    await c.patch("/api/bids/ulster", json={"team": [{"name": "Tom Okafor"}]})
    m = (await c.get("/api/bids/ulster")).json()
    nos = {d["doc_id"]: d["no"] for d in m["documents"]}
    for doc_id, no in nos.items():
        fields = {"confirmed": True}
        if doc_id == "RFP":
            fields["issue_date"] = "2026-07-01"
        if doc_id == "ADD1":
            fields.update(playbook="change-addendum", issue_number=1, issue_date="2026-08-01")
        if doc_id == "call":
            speakers = {s["name"]: s["id"] for s in next(d for d in m["documents"] if d["doc_id"] == "call")["speakers"]}
            fields.update(speakers=[{"id": speakers["Dana Pike"], "side": "buyer"}, {"id": speakers["Tom Okafor"], "side": "ours"}],
                          speakers_confirmed=True)
        r = await c.patch(f"/api/bids/ulster/documents/{no}", json=fields)
        assert r.status_code == 200, r.text
    return nos
