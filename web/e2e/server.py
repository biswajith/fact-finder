"""The server the Playwright tests run against: the real API and the built frontend, over a scratch copy of the golden Durham
bid, with scripted models and no API key. No model is called.

    uv run python web/e2e/server.py --port 8797 --root web/e2e/.scratch

The scratch folder is made new each time the server starts, so it must be a `.scratch*` folder directly under web/e2e:
any other root is refused, never deleted. Never use the port of a real server (8765).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import sys
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
E2E = REPO / "web" / "e2e"
sys.path[:0] = [str(REPO / "tests"), str(REPO / "tests" / "fixtures" / "golden"), str(REPO / "tests" / "fixtures" / "harbor")]

import chatkit  # noqa: E402
import harbor  # noqa: E402  (tests/fixtures/harbor/harbor.py: a second, made-up bid: an RFP, Addendum No. 1 and a buyer call)
import load  # noqa: E402  (tests/fixtures/golden/load.py: the Durham bid in the layout the API reads)
import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402
from apikit import ScriptedModels, create_app, make_services, settings_for  # noqa: E402
from ledger_kit import cite_all  # noqa: E402
from apikit_bids import fake_checker, handler, small_model  # noqa: E402
from conftest import ScriptedClient  # noqa: E402
from fact_extractor.chat import ChatStore, ask  # noqa: E402
from fact_extractor.ledger import Ledger  # noqa: E402
from fact_extractor.outline.stored import store_outline  # noqa: E402
from fact_extractor.llm import ChatEvent, Scripted  # noqa: E402

from fact_extractor.api.services import STATIC, MupdfRenderer  # noqa: E402
from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402
from fact_extractor.summaries import SummaryService  # noqa: E402

FORBIDDEN_PORT = 8765

# What the scripted picture model reads off every picture: a diagram whose first line states a requirement ("must"), so
# the scripted labeller makes a fact of it (pictures.spec.ts).
SCOPE_READING = json.dumps({"kind": "diagram", "carries_information": True, "title": "Repairs service",
                            "lines": ["The repairs desk must log every call", "Engineers attend from the depot"]})


def scratch_runs(root: Path) -> Path:
    """A new runs folder under `root` holding the Durham bid and the made-up Harbor bid, built. `root` is deleted first, so only a `.scratch*` folder
    directly under web/e2e is accepted."""
    if root.parent != E2E or not root.name.startswith(".scratch"):
        raise SystemExit(f"--root must be a .scratch* folder directly under {E2E}, not {root}: it is deleted at each start")
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    runs = load.new_runs_copy(root)
    build(Bid(Layout(runs), "durham"))
    harbor.install(runs)  # its results are written by hand: building it calls no model
    build(Bid(Layout(runs), harbor.BID))
    return runs


GOLIVE = "The City expects go-live in 2026 (see [{fact}]). The call and the RFP agree on the date, so no conflict is open for it."


NO_SCRIPT = "(no script for this message)"
MARKER = "{marker}"  # in a scripted answer: the marker of the write-up, chart or table the turn's summarise, chart or table call stored


def _writeup_plan(user: str) -> str:
    """A write-up plan from the facts shown: the first table's first fact under a section that shows the table, and the
    first two facts as an opening section. Deterministic, so the test knows what it reads."""
    facts = dict(re.findall(r"^\[(f_[0-9a-f]{10})\] \([A-Z]+\) (.+)$", user, re.M))
    tables = re.findall(r"^(T\d+): table from document \d+, .*?; facts (f_[0-9a-f]{10})", user, re.M)
    first = list(facts)[:2]
    sections = [{"heading": "What the documents say", "show": [], "takeaway": "",
                 "claims": [{"statement": facts[f], "fact_ids": [f]} for f in first]}]
    if tables:
        tid, fid = tables[0]
        sections.append({"heading": "From a table", "show": [tid], "takeaway": "", "claims": [{"statement": facts[fid], "fact_ids": [fid]}]})
    return json.dumps({"title": "Summary of the bid", "sections": sections})


def _define(user: str) -> str:
    """DEFINE (Overview widgets): insurance asked for is the contract's insurance facts; anything else, the dates; "a table"
    is a table of each deadline and its date."""
    asked = user.rsplit("REQUEST\n", 1)[-1].strip()
    if "insurance" in asked.lower():
        return json.dumps({"title": "Insurance requirements", "about": asked, "codes": ["C"], "words": ["insur"]})
    form = {"shape": "table", "columns": ["Deadline", "Date"]} if "table" in asked.lower() else {}
    return json.dumps({"title": "Key deadlines", "about": asked, "codes": ["D"], "words": ["due"], **form})


def _table(user: str) -> str:
    """A widget's table: a row for each fact given, its text in the first column and the rest empty."""
    width = len(json.loads(user.split("COLUMNS\n", 1)[1].split("\n", 1)[0]))
    facts = re.findall(r"^\[(f_[0-9a-z_]+)\] \([A-Z]+\) (.+)$", user, re.M)
    return json.dumps({"title": "Table of the bid", "rows": [{"cells": [t, *[""] * (width - 1)], "fact_ids": [f]} for f, t in facts]})


def _refine(user: str) -> str:
    """REFINE: "leave out our notes" leaves out level 4; "leave out <word>" excludes the word; "add a column for <name>"
    adds a column; "also include <word>" adds the word; the rest is kept."""
    now = json.loads(user.split("ITS FACTS ARE PICKED BY\n", 1)[1].split("\n\n", 1)[0])
    said = user.rsplit("THE READER SAYS\n", 1)[-1].strip().lower()
    if "our notes" in said:
        return json.dumps({**now, "skip_levels": [4], "did": "Left out our own notes."})
    if said.startswith("add a column for "):
        name = said.removeprefix("add a column for ").strip().capitalize()
        return json.dumps({**now, "columns": [*now["columns"], name], "did": f"Added a column for {name}."})
    if said.startswith("leave out "):
        word = said.removeprefix("leave out ").strip()
        return json.dumps({**now, "without": [*now["without"], word], "did": f"Left out facts about {word}."})
    word = said.removeprefix("also include").strip()
    return json.dumps({**now, "words": [*now["words"], word], "did": f"Also took facts about {word}."})


def summaries_model(system: str, user: str) -> str:
    """The summaries model: the Overview's rows as the tests always had them, the chat's write-ups (DECISIONS 9.36), and
    the Overview widgets' DEFINE and REFINE."""
    if system.startswith("You turn what a member of a bid team asks to see"):
        return _define(user)
    if system.startswith("You correct which facts a widget"):
        return _refine(user)
    if system.startswith("You write a table"):
        return _table(user)
    if system.startswith("You plan a summary"):
        return _writeup_plan(user)
    if system.startswith("You write a summary"):
        plan = json.loads(user)
        return json.dumps({"title": plan["title"], "sections": [{"heading": s["heading"], "text": " ".join(s["claims"])} for s in plan["sections"]]})
    return cite_all(system, user)


class ChatByMessage(chatkit.ScriptedChat):
    """A scripted chat model that answers by the customer's message, not by position, so the tests can chat in any order and
    any number of times. Played in order, one script was used up by the first test that chatted, and a later test then
    passed on the reply an earlier test had left in the chat.

    The message being answered is the newest customer message: the calls of one turn do not all end with it (with planning
    on, the first call ends with the planning instruction). Its turns start again when the message changes, or when the
    same message is sent again after its turns were played out."""

    def __init__(self, script: dict[str, list[Sequence[ChatEvent]]]) -> None:
        super().__init__()
        self.script = script
        self.answering: str | None = None

    async def stream(self, messages, tools, *, cache_key=None, allow_tools=True, effort=None) -> AsyncIterator[ChatEvent]:  # type: ignore[override,no-untyped-def]
        said = next((str(m["content"] or "") for m in reversed(messages) if m["role"] == "user"), "")
        if said != self.answering or not self.turns:
            self.answering = said
            self.turns = list(next((turns for start, turns in self.script.items() if said.startswith(start)), [[NO_SCRIPT]]))
        marker = next((json.loads(str(m["content"])).get("marker", "") for m in reversed(messages)
                       if m["role"] == "tool" and '"marker"' in str(m["content"])), "")
        async for event in super().stream(messages, tools, cache_key=cache_key, allow_tools=allow_tools, effort=effort):
            yield event.replace(MARKER, marker) if isinstance(event, str) else event


def scripted_chat(runs: Path) -> ChatByMessage:
    """The chat model's answers to the messages the tests send: a plain answer; a plan that waits for a yes; the plan carried
    out. The turns name facts of the Durham bid, so they are written from its list."""
    ledger = Ledger(Bid(Layout(runs), "durham"))
    facts = ledger.state().facts
    golive = next(f["fact_id"] for f in facts if "go-live" in str(f["text"]).lower())
    number = next(f["fact_id"] for f in facts if f.get("key") == "solicitation.number" and f.get("doc_no") == 3 and f["status"] == "valid")
    by_text = {str(f["text"]): str(f["fact_id"]) for f in ledger.state().visible()}
    full, part, seasonal = (by_text[f"{k}-time employees: {n}."] if k != "Seasonal" else by_text[f"Seasonal employees: {n}."]
                            for k, n in (("Full", "2,459"), ("Part", "258"), ("Seasonal", "186")))
    issued, questions, due = (by_text[t] for t in ("RFP issued: 2024-05-10; proposals due: 2024-06-10.",
                                                     "Questions due: 2024-05-24 at 2 pm ET.", "Proposals due: 2024-06-10 at 2 pm ET."))
    total = by_text["Total employees: 2,903."]
    shortlist, talks = (next(i for t, i in by_text.items() if t.startswith(p)) for p in ("Short-listed proponents notified", "Partner presentations"))
    dates = ["award.date", "briefing-call.date", "final-partner-recommendation.date", "meeting.date", "payroll.go-live.date", "presentation.date",
             "presentations.date"]  # the keys of Durham that end in .date: set_value on any of them is refused as Ambiguous for "the date"
    picked = ask.value_option(ledger.state(), ledger.state().value("payroll.go-live.date"))["label"]  # the label of the button the test clicks
    plan = chatkit.call("propose_plan", "b", steps=[f"Change [{number}] to state the RFP number in full", "Answer"], changes=[{"op": "edit", "id": number}],
                        findings=f"[{number}] gives the number in short form.", assumed="You meant the RFP's own solicitation fact.")
    return ChatByMessage({
        "When is go-live?": [
            [chatkit.call("search", "a", query="go-live date")],
            [chatkit.call("propose_plan", "p", steps=["Look up the go-live date", "Answer"], changes=[], findings=f"[{golive}] gives the date.")],
            [chatkit.call("update_plan", "u", done=[1, 2])],
            [GOLIVE.format(fact=golive)],
        ],
        # A yes/no question about the documents (DECISIONS 9.43): the short answer, and a button that asks for the detail.
        "Did the RFP specify an outline?": [["Yes: Proposal Format lists ten items the proposal must contain.\n[[more:Show the ten items]]"]],
        "Show the ten items": [["The ten items are listed in Proposal Format."]],
        "Write the solicitation number out in full": [[plan]],
        # A plan that lists an edit and never makes it: the reply's report says so, and the plan's line says not every step was done.
        "Change the full-time employee count to 2,500": [
            [chatkit.call("propose_plan", "p", steps=[f"Change [{full}] to say 2,500", "Answer"], changes=[{"op": "edit", "id": full}],
                          findings=f"[{full}] says 2,459.")],
            [chatkit.call("update_plan", "u", done=[2])],
            ["I could not change the count."],
        ],
        "Summarise the bid": [
            [chatkit.call("search", "s", query="scope")],
            [chatkit.call("propose_plan", "p", steps=["Write the summary", "Answer"], changes=[], findings="The customer wants a summary.")],
            [chatkit.call("summarise", "w", about="the bid"), chatkit.call("update_plan", "u", done=[1])],
            [f"Here is the summary.\n{MARKER}"],
        ],
        "Put the procurement dates in a table": [
            [chatkit.call("search", "s", query="procurement dates")],
            [chatkit.call("propose_plan", "p", steps=["Write the table", "Answer"], changes=[], findings="The RFP gives the dates.")],
            [chatkit.call("table", "t", about="the procurement dates", columns=["Event", "Date"], fact_ids=[issued, questions, due]),
             chatkit.call("update_plan", "u", done=[1])],
            [f"The procurement dates.\n{MARKER}"],
        ],
        # Charts (DECISIONS 9.37): each gives one value no fact states, which the server drops.
        "Chart the employees by type": [
            [chatkit.call("search", "s", query="employees")],
            [chatkit.call("propose_plan", "p", steps=["Draw the chart", "Answer"], changes=[], findings="Table 3 gives the counts.")],
            [chatkit.call("chart", "c", kind="bar", title="Employees by type", unit="employees", points=[
                {"label": "Full-time", "value": 2459, "fact_ids": [full]}, {"label": "Part-time", "value": 258, "fact_ids": [part]},
                {"label": "Seasonal", "value": 186, "fact_ids": [seasonal]}, {"label": "Contractors", "value": 40, "fact_ids": [full]}]),
             chatkit.call("update_plan", "u", done=[1])],
            [f"Employees by type, from Table 3.\n{MARKER}"],
        ],
        "Chart the staff by group": [  # three series, each with one value its fact states
            [chatkit.call("search", "s", query="employees")],
            [chatkit.call("propose_plan", "p", steps=["Draw the chart", "Answer"], changes=[], findings="Table 3 gives the counts.")],
            [chatkit.call("chart", "c", kind="bar", title="Staff by group", unit="employees", points=[
                {"label": "Now", "series": "Full-time", "value": 2459, "fact_ids": [full]}, {"label": "Now", "series": "Part-time", "value": 258, "fact_ids": [part]},
                {"label": "Now", "series": "Seasonal", "value": 186, "fact_ids": [seasonal]}]),
             chatkit.call("update_plan", "u", done=[1])],
            [f"Staff by group, from Table 3.\n{MARKER}"],
        ],
        "Show the procurement schedule as a Gantt chart": [
            [chatkit.call("search", "s", query="schedule")],
            [chatkit.call("propose_plan", "p", steps=["Draw the chart", "Answer"], changes=[], findings="The RFP gives the dates.")],
            [chatkit.call("chart", "c", kind="gantt", title="Procurement schedule", tasks=[
                {"task": "Questions", "start": "2024-05-10", "end": "2024-05-24", "fact_ids": [issued, questions]},
                {"task": "Proposals due", "start": "2024-06-10", "fact_ids": [due]},
                {"task": "Short-list", "after": "Proposals due", "offset": 30, "offset_unit": "days", "fact_ids": [shortlist]},
                {"task": "Presentations", "after": "Short-list", "offset": 60, "fact_ids": [talks]},
                {"task": "Award", "start": "2024-12-01", "fact_ids": [due]}]),
             chatkit.call("update_plan", "u", done=[1])],
            [f"The schedule the RFP gives.\n{MARKER}"],
        ],
        # A calendar (DECISIONS 9.45): one event is counted 30 days after another, and the staff count event cites a fact that names no date, which the server drops.
        "Give me a calendar of the procurement dates": [
            [chatkit.call("search", "s", query="procurement dates")],
            [chatkit.call("propose_plan", "p", steps=["Make the calendar", "Answer"], changes=[], findings="The RFP gives the dates.")],
            [chatkit.call("calendar", "c", title="Procurement dates", events=[
                {"name": "Proposals due", "fact_id": due}, {"name": "RFP issued", "fact_id": issued, "date": "2024-05-10"},
                {"name": "Questions due", "fact_id": questions}, {"name": "Staff count", "fact_id": full},
                {"name": "Short-list", "fact_id": shortlist, "after": "Proposals due", "offset": 30, "offset_unit": "days"}]),
             chatkit.call("update_plan", "u", done=[1])],
            [f"The dates the RFP gives.\n{MARKER}"],
        ],
        # A keyed value the chat changes (DECISIONS 8.3): the fact stays as a record and shows the value that holds now.
        "Total employees is now 3,050": [
            [chatkit.call("propose_plan", "p", steps=[f"Set the total employee count to 3,050 [{total}]", "Answer"], changes=[],
                          findings=f"[{total}] states 2,903.")],
            [chatkit.call("set_value", "v", key="total-employees.count", value="3,050 employees", kind="update",
                          reason="The customer said total employees is now 3,050"), chatkit.call("update_plan", "u", done=[1])],
            [f"Total employees is now 3,050 [{total}]."],
        ],
        # The chat asks with choices (DECISIONS 9.40): set_value is refused as Ambiguous, and the model asks with every key it listed.
        "Move the date to 2 January 2027": [
            [chatkit.call("propose_plan", "p", steps=["Change the date", "Answer"], changes=[], findings="The customer wants a date moved.")],
            [chatkit.call("set_value", "v", key="award.date", value="2027-01-02", kind="update", reason="The customer asked to move the date")],
            [chatkit.call("ask_customer", "q", question="Which of these dates do you mean?", kind="value", options=dates)],
        ],
        # The click on the go-live button: the message is its label, and the key it names goes through.
        picked: [
            [chatkit.call("propose_plan", "p", steps=["Change the date", "Answer"], changes=[], findings="The customer picked the date.")],
            [chatkit.call("set_value", "v", key="payroll.go-live.date", value="2027-01-02", kind="update", reason="The customer picked this date"),
             chatkit.call("update_plan", "u", done=[1])],
            ["The payroll go-live date is now 2027-01-02."],
        ],
        # The model writes prose after the refusal and never asks: code asks with the keys the refusal listed.
        "Change the duration to 20 minutes": [
            [chatkit.call("propose_plan", "p", steps=["Change the duration", "Answer"], changes=[], findings="The customer wants a duration changed.")],
            [chatkit.call("set_value", "v", key="presentation.duration", value="20 minutes", kind="update", reason="The customer asked for it")],
            ["I could not tell which duration you mean, so I changed nothing."],
        ],
        "Yes, go ahead.": [  # what the plan card's "Yes, proceed" sends
            [chatkit.call("edit_fact", "e", fact_id=number, text="The solicitation number is RFP 24-0031.", reason="The customer asked for it in full"),
             chatkit.call("update_plan", "v", done=[1, 2])],
            ["Done: the solicitation number is written out in full."],
        ],
    })


OUTLINE_MARKDOWN = "# Response outline\n\n1. Cover letter\n2. Pricing schedule (returned as pricing.xlsx)\n3. Social value plan\n"


def outline_record() -> dict[str, object]:
    """A small stored outline: three parts (the buyer prescribed one, the app proposed one, one comes back as a file) and one open question."""
    totals = {"total": 12, "in_parts": 8, "group": 0, "whole": 1, "left_out": 3, "no_response": 0, "not_criteria": 0, "not_placed": 1}
    part = {"limit": "", "group": "", "buyer_words": "", "rules": [], "plan": "", "plan_faults": []}
    return {
        "about": "The response to the Durham payroll RFP", "created": "2026-12-06T20:00:00Z", "built_from": [], "model": "scripted",
        "parts": [
            {**part, "key": "cover-letter", "title": "Cover letter", "kind": "section", "proposed": False, "returned_as": [], "items": ["i1", "i2", "i3"]},
            {**part, "key": "pricing", "title": "Pricing schedule", "kind": "attachment", "proposed": False, "returned_as": ["pricing.xlsx"], "items": ["i4", "i5"]},
            {**part, "key": "social-value", "title": "Social value plan", "kind": "section", "proposed": True, "returned_as": [], "items": ["i6", "i7", "i8"]},
        ],
        "groups": [], "items": [],
        "totals": {"requirement": totals, "criterion": {**totals, "total": 0, "in_parts": 0, "whole": 0, "left_out": 0, "not_placed": 0},
                   "gate": {**totals, "total": 0, "in_parts": 0, "whole": 0, "left_out": 0, "not_placed": 0}},
        "questions": [{"question": "Should the social value plan be its own part?", "kind": "part",
                       "options": [{"key": "own", "label": "Its own part"}, {"key": "inside", "label": "Inside the cover letter"}], "finding": "social-value-part", "reason": ""}],
        "repair": None, "faults": [], "calls": {}, "markdown": OUTLINE_MARKDOWN,
    }


def add_test_routes(app: FastAPI, runs: Path) -> None:
    """Routes only this server has, to set data up that no scripted chat can make (a session log with known seconds)."""

    @app.post("/api/test/timed-session")
    async def timed_session() -> dict[str, str]:
        """A new session of Durham whose log is `chatkit.timed_session`: two turns with known seconds. The Developer page's
        Chat log tab shows where they went (timing.spec.ts)."""
        store = ChatStore(Bid(Layout(runs), "durham"))
        store.clear()  # a new session, not more events in one a test already made
        sid = store.session()
        store.append_events(sid, chatkit.timed_session(sid))
        return {"session_id": sid}

    @app.post("/api/test/outline")
    async def make_outline() -> dict[str, str]:
        """Stores the small outline in Durham and returns its ID, so a test can show it (outline.spec.ts). The ID comes from the record, so asking again is the same file."""
        return {"id": str(store_outline(Bid(Layout(runs), "durham").paths, outline_record())["id"])}

    held = {"tool": asyncio.Event(), "done": asyncio.Event()}

    @app.post("/api/test/held-chat")
    async def held_chat() -> StreamingResponse:
        """A chat reply that stops after two progress lines of the outline tool until `/api/test/held-chat/release/tool`, sends the tool's own
        event and waits again for `/api/test/held-chat/release/done`, then sends the answer and done. A test sends the page's chat message
        here to see a progress line while the tool runs and the turn still going once it has ended."""
        for e in held.values():
            e.clear()

        async def events() -> AsyncIterator[str]:
            def sse(e: dict[str, object]) -> str:
                return f"data: {json.dumps(e)}\n\n"
            yield sse({"type": "progress", "name": "outline", "text": "listing 142 items"})
            yield sse({"type": "progress", "name": "outline", "text": "placing 142 items"})
            await held["tool"].wait()
            yield sse({"type": "tool", "name": "outline", "label": "Made the outline", "ok": True})
            await held["done"].wait()
            yield sse({"type": "text", "delta": "The outline is ready."})
            yield sse({"type": "done", "message": {"id": "m_held", "role": "assistant", "at": "2026-12-06T20:00:00Z", "text": "The outline is ready."}})
        return StreamingResponse(events(), media_type="text/event-stream")

    @app.post("/api/test/held-chat/release/{stage}")
    async def release_held_chat(stage: str) -> dict[str, bool]:
        held[stage].set()
        return {"ok": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.port == FORBIDDEN_PORT:
        raise SystemExit("port 8765 is for a real server")
    runs = scratch_runs(args.root.resolve())
    summaries = SummaryService(Scripted(completions=summaries_model))
    models = ScriptedModels(ScriptedClient(handler), ScriptedClient(small_model), summaries,
                            picture_client=Scripted(readings=lambda _call: SCOPE_READING))
    services = make_services(runs, chat=scripted_chat(runs), planning=chatkit.planning("risky", "approve"), models=models, checker=fake_checker(),
                             static=STATIC, renderer=MupdfRenderer(), summaries=summaries)
    settings = settings_for(runs, has_api_key=True, compose_effort=None)  # a key is claimed so the chat is on; no model is called
    app = create_app(settings, services)
    add_test_routes(app, runs)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
