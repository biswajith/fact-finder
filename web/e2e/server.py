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
from typing import Literal

REPO = Path(__file__).resolve().parents[2]
E2E = REPO / "web" / "e2e"
sys.path[:0] = [str(REPO / "tests"), str(REPO / "tests" / "fixtures" / "golden"), str(REPO / "tests" / "fixtures" / "harbor")]

import chatkit  # noqa: E402
import harbor  # noqa: E402  (tests/fixtures/harbor/harbor.py: a second, made-up bid: an RFP, Addendum No. 1 and a buyer call)
import load  # noqa: E402  (tests/fixtures/golden/load.py: the Durham bid in the layout the API reads)
import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402
from apikit import ScriptedModels, create_app, make_services, settings_for  # noqa: E402
from ledger_kit import cite_all  # noqa: E402
from apikit_bids import fake_checker, handler, small_model  # noqa: E402
from conftest import ScriptedClient, task_name  # noqa: E402
from fact_extractor.chat import ChatStore, ask  # noqa: E402
from fact_extractor.ledger import Ledger, entries  # noqa: E402
from fact_extractor.matrix import MatrixService  # noqa: E402
from fact_extractor.outline import fingerprint, gather  # noqa: E402
from fact_extractor.outline.stored import store_outline  # noqa: E402
from fact_extractor.llm import ChatEvent, Scripted  # noqa: E402

from fact_extractor.api.services import STATIC, MupdfRenderer, Services  # noqa: E402
from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout, append_jsonl, read_json, write_json  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402

FORBIDDEN_PORT = 8765

# What the scripted picture model reads off every picture: a diagram whose first line states a requirement ("must"), so
# the scripted labeller makes a fact of it (pictures.spec.ts).
SCOPE_READING = json.dumps({"kind": "diagram", "carries_information": True, "title": "Repairs service",
                            "lines": ["The repairs desk must log every call", "Engineers attend from the depot"]})


def small_with_policy(req: object) -> str:
    """The small model, and the company-rules check (POLICY): a statement breaks a rule when it holds a word of five letters or more from
    the rule's name (so a rule named "Contract length" is broken by any statement about a contract). Nothing about any real document."""
    if task_name(req) == "POLICY-JOIN":
        return "END|0\n"  # nothing joins: each statement of the scripted check has its own words
    if task_name(req) != "POLICY":
        return small_model(req)
    task = req.task  # type: ignore[attr-defined]
    rules = [(int(n), name.lower(), {w for w in re.findall(r"[a-z]{5,}", name.lower())}) for n, name in re.findall(r"^C(\d+)\|([^|]*)\|", task, re.M)]
    out = []
    for n, source, text in re.findall(r"^S(\d+)\|[^|]*\|([^|]*)\|(.*)$", task, re.M):
        out += [f"S{n}|C{c}|a {name} term in {source}|a {name} within our rule" for c, name, words in rules if any(w in text.lower() for w in words)]
    return "\n".join(out) + "\n"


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


TEAM_BID = "tidewater"
# The bid team's changes in `tidewater` (DECISIONS 7.5): (key, value, source, when, why). Addendum 1 was issued 2027-02-24 and
# added at 09:00 that day: the first change was made earlier that day, so the addendum asks; the second four days before, so
# the addendum's later issue applies by itself.
TEAM_CHANGES = (("proposal.due", "2027-03-15 14:00 PT", "ui", "2027-02-24T08:00:00Z", "The buyer moved it on the phone"),
                ("demonstrations.date", "2027-04-01", "chat", "2027-02-20T10:00:00Z", "The customer said the demonstrations moved"))


def harbor_copy(runs: Path, bid_id: str, name: str) -> Bid:
    """A new bid `bid_id` holding Harbor's three documents, each added to the bid when it was read; not built yet."""
    layout = Layout(runs)
    harbor_bid, bid = Bid(layout, harbor.BID), Bid(layout, bid_id)
    if bid.folder.exists():
        shutil.rmtree(bid.folder)
    shutil.copytree(harbor_bid.folder / "files", bid.folder / "files")
    read_at = {d[1]: d[6].replace("+00:00", "Z") for d in harbor.DOCS}
    manifest = read_json(harbor_bid.paths.manifest)
    write_json(bid.paths.manifest, {**manifest, "bid_id": bid_id, "deal_id": bid_id, "name": name,
                                    "documents": [{**d, "added_at": read_at[d["doc_id"]]} for d in manifest["documents"]]})
    return bid


def team_bid(runs: Path) -> None:
    """Makes the bid `tidewater` anew: Harbor's three documents with the team's changes made between them; built, and the choices
    the documents make themselves written (`apply_documents`)."""
    bid = harbor_copy(runs, TEAM_BID, "Tidewater")
    for key, value, source, at, why in TEAM_CHANGES:
        append_jsonl(bid.paths.corrections, {**entries.make("set_value", source, fields={"key": key, "value": value, "kind": "update"},
                                                            reason=why), "at": at})
    build(bid)
    Ledger(bid).apply_documents()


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
    harbor_due = harbor.fact_id(harbor.RFP, "p1.4")  # the made-up Harbor bid's proposals-due fact, for the Bids-page chat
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
        # The Bids-page chat (chat/home): it reads the same scripted model. No bid in context, it calls list_bids and answers; with bids, it looks in
        # each (one propose_plan carrying its findings ends the lookups) and one more answer combines them. A cite names its bid.
        "Which narrative proposals do we have?": [[chatkit.call("list_bids", "l", keys=["proposal.due"])],
                                                  ["You have two narrative proposals: Durham and Harbor."]],
        "When are proposals due at Durham?": [
            [chatkit.call("propose_plan", "p", steps=["Answer"], changes=[], findings=f"[{due}] gives the date.")],
            [f"Durham's proposals are due 2024-06-10 at 2 pm ET.\n[[source:durham/{due}]]"],
        ],
        "Compare the proposal dates": [
            [chatkit.call("propose_plan", "p", steps=["Answer"], changes=[], findings=f"[{due}] gives Durham's date.")],
            [chatkit.call("propose_plan", "p", steps=["Answer"], changes=[], findings=f"[{harbor_due}] gives Harbor's date.")],
            [f"Durham is due 2024-06-10, Harbor 2027-03-19.\n[[source:durham/{due}]]\n[[source:{harbor.BID}/{harbor_due}]]"],
        ],
        # A change asked for in the Bids-page chat: the lookups refuse it, and the answer points into the bid.
        "Change the solicitation number of Durham": [
            [chatkit.call("edit_fact", "e", fact_id=number, text="The solicitation number is RFP 24-0031.", reason="The customer asked")],
            [chatkit.call("propose_plan", "p", steps=["Answer"], changes=[], findings="Nothing was changed.")],
            ["I cannot change anything here. Open Durham to change this.\n[[open:durham]]"],
        ],
        # The bid's own chat changes its Overview (overview-chat.spec.ts): hiding a card is a ledger entry the Changes page shows with Undo.
        "Hide the Scoring card": [
            [chatkit.call("propose_plan", "p", steps=["Hide the Scoring card", "Answer"], changes=[], findings="The customer wants Scoring off the Overview.")],
            [chatkit.call("change_overview", "o", action="hide", card="scoring"), chatkit.call("update_plan", "u", done=[1])],
            ["The Scoring card is hidden."],
        ],
        "Yes, go ahead.": [  # what the plan card's "Yes, proceed" sends
            [chatkit.call("edit_fact", "e", fact_id=number, text="The solicitation number is RFP 24-0031.", reason="The customer asked for it in full"),
             chatkit.call("update_plan", "v", done=[1, 2])],
            ["Done: the solicitation number is written out in full."],
        ],
    })


OUTLINE_MARKDOWN = "# Response outline\n\n1. Cover letter\n2. Pricing schedule (returned as pricing.xlsx)\n3. Social value plan\n"


def outline_record() -> dict[str, object]:
    """A small stored outline: three parts (the buyer prescribed one, the app proposed one, one comes back as a file) and one open question.
    Its items count 12: eight placed (one a pass/fail condition whose requirement twin counts once with it), three left out and one
    not placed; its evaluation statement is not counted."""
    totals = {"total": 12, "in_parts": 8, "group": 0, "whole": 0, "left_out": 3, "no_response": 0, "not_criteria": 0, "not_placed": 1}
    where = ["in_parts"] * 8 + ["left_out"] * 3 + ["not_placed"]
    items: list[dict[str, str]] = [{"label": f"i{n}", "list": "gate" if n == 4 else "requirement", "where": w, "same_as": "i13" if n == 4 else ""}
                                   for n, w in enumerate(where, 1)]
    items += [{"label": "i13", "list": "requirement", "where": "in_parts", "same_as": "i4"}, {"label": "c1", "list": "criterion", "where": "in_parts", "same_as": ""}]
    part = {"limit": "", "group": "", "buyer_words": "", "rules": [], "plan": "", "plan_faults": []}
    return {
        "about": "The response to the Durham payroll RFP", "created": "2026-12-06T20:00:00Z", "built_from": [], "model": "scripted",
        "parts": [
            {**part, "key": "cover-letter", "title": "Cover letter", "kind": "section", "proposed": False, "returned_as": [], "items": ["i1", "i2", "i3"]},
            {**part, "key": "pricing", "title": "Pricing schedule", "kind": "attachment", "proposed": False, "returned_as": ["pricing.xlsx"], "items": ["i4", "i5"]},
            {**part, "key": "social-value", "title": "Social value plan", "kind": "section", "proposed": True, "returned_as": [], "items": ["i6", "i7", "i8"]},
        ],
        "groups": [], "items": items,
        "totals": {"requirement": totals, "criterion": {**totals, "total": 0, "in_parts": 0, "whole": 0, "left_out": 0, "not_placed": 0},
                   "gate": {**totals, "total": 0, "in_parts": 0, "whole": 0, "left_out": 0, "not_placed": 0}},
        "questions": [{"question": "Should the social value plan be its own part?", "kind": "part",
                       "options": [{"key": "own", "label": "Its own part"}, {"key": "inside", "label": "Inside the cover letter"}], "finding": "social-value-part", "reason": ""}],
        "repair": None, "faults": [], "calls": {}, "markdown": OUTLINE_MARKDOWN,
    }


OUTLINE_BID = "outlined"  # the outline page's own bid (outline-page.spec.ts), so Durham's outlines are never touched


def _part(key: str, title: str, kind: str, **kw: object) -> dict[str, object]:
    return {"key": key, "title": title, "kind": kind, "proposed": False, "limit": "", "from": [], "group": "", "buyer_words": "", "purpose": "",
            "tables": [], "returned_as": [], "returned_purpose": [], "items": [], "also": [], "criteria": [], "rules": [], "plan": None,
            "plan_faults": [], "guidance": [], **kw}


def _item(label: str, words: str, places: list[str], *, lst: str = "requirement", where: str = "in_parts", **kw: object) -> dict[str, object]:
    return {"label": label, "key": f"row:{label.lower()}", "list": lst, "text": words, "fact_ids": [], "heading": "", "places": places,
            "main": places[0] if places else "", "status": "", "reason": "", "where": where, "same_as": "", **kw}


def _instruction(iid: str, words: str, state: str, **kw: object) -> dict[str, object]:
    return {"id": iid, "source": "words", "words": words, "at": "2027-03-03T09:00:00+00:00", "state": state, "reason": "", "did": [],
            "guidance": [], "withdrawn_at": "", **kw}


# What the check of the draft stored (`repair`), as the outline tool writes it: the findings (an `asked` one is shown as a question), what
# each change did, the items moved and the parts before and after. "fixed": R2 moved to the pricing form; "both": that, and a question left for the team.
REPAIRS: dict[str, dict[str, object]] = {
    "none": {"after": {"parts": []}, "findings": [], "changes": []},
    "fixed": {"after": {"parts": []}, "moved_items": 1, "parts_before": 3, "parts_after": 3,
              "findings": [{"id": "F1", "what": "R2 asks for prices but is answered in S1", "state": "fixed", "parts": ["S1", "S2"]}],
              "changes": [{"finding": "F1", "did": "Moved R2 to S2"}]},
}
REPAIRS["both"] = {**REPAIRS["fixed"], "findings": [*REPAIRS["fixed"]["findings"],  # type: ignore[misc]
                   {"id": "F2", "what": "The case studies could be their own part or part of the technical approach", "state": "asked", "parts": ["S3"]}]}


def page_outline_record(repair: str = "none") -> dict[str, object]:
    """A full outline of the made-up Harbor bid, in the shape the outline tool stores (version 2): two volumes and a part of no volume,
    plans, an item answered in one part and mentioned in another, a pass/fail condition with its requirement twin, items for the
    whole response, for sending and left out, an open and an answered question, the customer's instructions in each state, and the
    due date the team set. R1 holds a fact of Harbor's open conflict on the contract term."""
    plan = {"what_it_is": "How berths are booked and gates run, day to day",
            "items": [{"label": "R1", "say": "Give the three-year term and the two renewal options", "nothing_to_write": False},
                      {"label": "G1", "say": "", "nothing_to_write": True}],
            "must_show": [{"text": "The berth booking screen", "labels": ["R1"]}], "risks": ["The term may be read as two years after the call"],
            "split": {"decision": "no split", "reason": "one topic", "at_part_level": [], "subsections": []}}
    question = {"finding": "M1-c0ffee", "question": "Should the gate fees be priced in the pricing form only?",
                "found": "The technical volume and the pricing form both ask for the gate fees.", "buyer_words": [],
                "why_open": "Neither says which part answers it.", "reason": "r",
                "options": [{"key": "1", "text": "Only in the pricing form", "change": {"tool": "remove_place", "labels": ["R2"], "from": "S1"},
                             "did": "Removed R2 from S1"},
                            {"key": "2", "text": "Keep it in both", "change": None, "did": ""}]}
    return {
        "version": 2, "about": "the whole response", "created": "2027-03-03T10:00:00+00:00", "built_from": "", "model": "scripted",
        "due": {"value": "19 March 2027 at 2pm", "source": "team", "doc": "", "set_on": "2027-03-02"},
        "parts": [_part("S1", "1 Technical approach", "section", group="V1", limit="20 pages", purpose="Shows how the berths and gates are run",
                        items=["R1", "G1"], also=["R2"], criteria=["C1"], plan=plan, guidance=["I1"]),
                  _part("S2", "Form B Pricing", "form", group="V2", purpose="Prices every line of the service", items=["R2"],
                        plan={"what_it_is": "The prices", "items": [{"label": "R2", "say": "A fee for each gate", "nothing_to_write": False}],
                              "must_show": [], "risks": [], "split": {"decision": "no split", "reason": "one table", "at_part_level": [], "subsections": []}},
                        plan_faults=["must_show names R9, which is not an item of the part"]),
                  _part("S3", "Case studies", "section", proposed=True, items=["R3"])],
        "groups": [{"key": "V1", "title": "Volume 1 Technical", "parts": ["S1"]}, {"key": "V2", "title": "Volume 2 Commercial", "parts": ["S2"]}],
        "returned_as": [],
        "items": [_item("R1", "Offer a three-year initial term with two one-year renewal options", ["S1"], heading="4.1 Contract term", fact_ids=[harbor.fact_id(harbor.RFP, "p1.11")]),
                  _item("R2", "Price the gate fees for each gate", ["S2", "S1"], heading="6.2 Prices"),
                  _item("G1", "Hold a current port security certificate", ["S1"], lst="gate", same_as="R5", heading="4.2 Security"),
                  _item("R5", "Hold a current port security certificate", ["S1"], same_as="G1"),
                  _item("R3", "Give two case studies from other ports", ["S3"], heading="5.1 Experience"),
                  _item("R6", "Number every page", ["V1"]),
                  _item("R7", "Write in plain English", ["whole"]),
                  _item("C1", "The approach is scored for realism (40 points)", ["S1"], lst="criterion"),
                  _item("C2", "The whole response is scored for clarity (10 points)", ["whole"], lst="criterion"),
                  _item("R8", "Deliver two printed copies to the Authority's office", [], where="sending", reason="packaging and delivery"),
                  _item("R9", "The Authority may cancel the tender", [], where="left_out", reason="a right of the buyer, not ours to answer"),
                  _item("R10", "The Authority will publish the award", [], where="no_response", reason="tells us what the buyer does"),
                  _item("C3", "Prices are compared across bidders", [], lst="criterion", where="not_criteria", reason="no score is given"),
                  _item("R11", "Hold insurance of 5 million", [], where="not_placed", reason="no part fits")],
        "questions": [question], "answers": [{"question": "Where do the case studies go?", "answer": "In their own part", "changed": True}],
        "answered_from": "",
        "instructions": [_instruction("I1", "in the technical part, lead with the berth booking screen", "applied", guidance=["S1"],
                                      did=["Guidance for S1 (1 Technical approach)"]),
                         _instruction("I2", 'asked "Where is the price?", they answered: in the pricing annex', "not applied", source="answer",
                                      reason="the outline has no pricing annex now"),
                         _instruction("I3", "drop the case studies part", "withdrawn", withdrawn_at="2027-03-03T11:00:00+00:00"),
                         _instruction("I4", "put the case studies last", "applied", did=["Moved S3 (Case studies) to the end"])],
        "repair": REPAIRS[repair], "resume": {"structure_source": "buyer"},
        "faults": [], "calls": {}, "markdown": "# Response outline\n\n1. 1 Technical approach\n2. Form B Pricing\n3. Case studies\n",
    }


def outline_bid(runs: Path, services: Services, made: str, repair: str = "none") -> dict[str, str]:
    """Makes the bid `outlined` anew (a copy of Harbor, built) and, unless `made` is "none", stores the full outline in it: "fresh"
    with the fingerprint of the bid as it is, so it is not stale; "stale" with another, as if the bid changed after it was made."""
    bid = harbor_copy(runs, OUTLINE_BID, "Outlined")
    build(bid)
    if made == "none":
        return {"bid": OUTLINE_BID, "id": ""}
    return store_page_outline(bid, services, made, repair)


def store_page_outline(bid: Bid, services: Services, made: str = "fresh", repair: str = "none") -> dict[str, str]:
    """Stores the full outline in the bid `outlined` as it is, "fresh" (not stale) or "stale", with the record of the check's `repair`."""
    ledger = services.ledgers.of(bid)
    view = MatrixService(services.holder.model).view(ledger)
    built_from = fingerprint(gather(bid, ledger, view), view) if made == "fresh" else "made before the bid changed"
    stored = store_outline(bid.paths, {**page_outline_record(repair), "built_from": built_from})
    return {"bid": OUTLINE_BID, "id": str(stored["id"])}


def add_test_routes(app: FastAPI, runs: Path, services: Services) -> None:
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

    @app.post("/api/test/read-bid")
    async def make_read_bid(bid: str, name: str) -> dict[str, str]:
        """Makes the bid `bid` anew: Harbor's three documents, read and built, not laid out by the assistant (overview-agent.spec.ts,
        overview-chat.spec.ts, which then lay it out with `POST /api/bids/{bid}/overview/arrange`). The bid ID must be one the tests own."""
        if bid in (harbor.BID, "durham", TEAM_BID, OUTLINE_BID):
            raise HTTPException(400, f"{bid} is another test's bid")
        build(harbor_copy(runs, bid, name))
        return {"bid": bid}

    @app.post("/api/test/team-bid")
    async def make_team_bid() -> dict[str, str]:
        """Makes the bid `tidewater` anew, a value of it under review against Addendum 1 (team-corrections.spec.ts)."""
        team_bid(runs)
        return {"bid": TEAM_BID}

    @app.post("/api/test/outline")
    async def make_outline() -> dict[str, str]:
        """Stores the small outline in Durham and returns its ID, so a test can show it (outline.spec.ts). The ID comes from the record, so asking again is the same file."""
        return {"id": str(store_outline(Bid(Layout(runs), "durham").paths, outline_record())["id"])}

    @app.post("/api/test/outline-page")
    async def make_outline_page(made: Literal["fresh", "stale", "none"] = "fresh", repair: Literal["none", "fixed", "both"] = "none") -> dict[str, str]:
        """Makes the bid `outlined` anew with the full outline stored `fresh` (not stale), `stale`, or `none`, its check having `repair`ed
        nothing, one finding or a fixed and an asked one (outline-page.spec.ts, outline-live.spec.ts)."""
        return outline_bid(runs, services, made, repair)

    @app.post("/api/test/outline-page/store")
    async def store_outline_page(repair: Literal["none", "fixed", "both"] = "none") -> dict[str, str]:
        """Stores the full outline (fresh) in the bid `outlined` as it is, with the record of what its check repaired, as the outline tool
        would at the end of its run, so a test that held the chat's turn open sees the page switch to it when the turn ends."""
        return store_page_outline(Bid(Layout(runs), OUTLINE_BID), services, repair=repair)

    held = {"tool": asyncio.Event(), "done": asyncio.Event()}

    @app.post("/api/test/held-chat")
    async def held_chat(tool: str = "outline") -> StreamingResponse:
        """A chat reply that says two progress lines of the tool `tool` (the outline tool unless named) and stops until
        `/api/test/held-chat/release/tool`, sends the tool's own event and waits again for `/api/test/held-chat/release/done`, then
        sends the answer and done. A test sends the page's chat message here to see a progress line while the tool runs and the
        turn still going once it has ended."""
        for e in held.values():
            e.clear()

        async def events() -> AsyncIterator[str]:
            def sse(e: dict[str, object]) -> str:
                return f"data: {json.dumps(e)}\n\n"

            yield sse({"type": "progress", "name": tool, "text": "listing 142 items"})
            yield sse({"type": "progress", "name": tool, "text": "placing 142 items"})
            await held["tool"].wait()
            yield sse({"type": "tool", "name": tool, "label": "Made the outline", "ok": True})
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
    holder = ModelHolder(Scripted(completions=summaries_model))
    models = ScriptedModels(ScriptedClient(handler), ScriptedClient(small_with_policy), holder,
                            picture_client=Scripted(readings=lambda _call: SCOPE_READING))
    services = make_services(runs, chat=scripted_chat(runs), planning=chatkit.planning("risky", "approve"), models=models, checker=fake_checker(),
                             static=STATIC, renderer=MupdfRenderer(), holder=holder)
    settings = settings_for(runs, has_api_key=True, compose_effort=None)  # a key is claimed so the chat is on; no model is called
    app = create_app(settings, services)
    add_test_routes(app, runs, services)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
