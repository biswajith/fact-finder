"""The server the Playwright tests run against: the real API and the built frontend, over a scratch copy of the golden Durham
bid, with scripted models and no API key. No model is called.

    uv run python web/e2e/server.py --port 8797 --root web/e2e/.scratch

The scratch folder is made new each time the server starts. Never use the port of a real server (8765).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "tests"), str(REPO / "tests" / "fixtures" / "golden")]

import chatkit  # noqa: E402
import load  # noqa: E402  (tests/fixtures/golden/load.py: the Durham bid in the layout the API reads)
import uvicorn  # noqa: E402
from apikit import ScriptedModels, create_app, make_services, settings_for  # noqa: E402
from ledger_kit import cite_all  # noqa: E402
from apikit_bids import fake_checker, handler, small_model  # noqa: E402
from conftest import ScriptedClient  # noqa: E402
from fact_extractor.ledger import Ledger  # noqa: E402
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
    """A new runs folder under `root` holding the Durham bid, built."""
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    runs = load.new_runs_copy(root)
    build(Bid(Layout(runs), "durham"))
    return runs


GOLIVE = "The City expects go-live in 2026 (see [{fact}]). The call and the RFP agree on the date, so no conflict is open for it."


NO_SCRIPT = "(no script for this message)"
SUMMARY = "{summary}"  # in a scripted answer: the marker of the write-up the turn's summarise call stored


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


def summaries_model(system: str, user: str) -> str:
    """The summaries model: the Overview's rows as the tests always had them, and the chat's write-ups (DECISIONS 1.18)."""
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
            yield event.replace(SUMMARY, marker) if isinstance(event, str) else event


def scripted_chat(runs: Path) -> ChatByMessage:
    """The chat model's answers to the messages the tests send: a plain answer; a plan that waits for a yes; the plan carried
    out. The turns name facts of the Durham bid, so they are written from its list."""
    ledger = Ledger(Bid(Layout(runs), "durham"))
    facts = ledger.state().facts
    golive = next(f["fact_id"] for f in facts if "go-live" in str(f["text"]).lower())
    number = next(f["fact_id"] for f in facts if f.get("key") == "solicitation.number" and f.get("doc_no") == 3 and f["status"] == "valid")
    plan = chatkit.call("propose_plan", "b", steps=[f"Change [{number}] to state the RFP number in full", "Answer"], changes=[{"op": "edit", "id": number}],
                        findings=f"[{number}] gives the number in short form.", assumed="You meant the RFP's own solicitation fact.")
    return ChatByMessage({
        "When is go-live?": [
            [chatkit.call("search", "a", query="go-live date")],
            [chatkit.call("propose_plan", "p", steps=["Look up the go-live date", "Answer"], changes=[], findings=f"[{golive}] gives the date.")],
            [chatkit.call("update_plan", "u", done=[1])],
            [GOLIVE.format(fact=golive)],
        ],
        "Write the solicitation number out in full": [[plan]],
        "Summarise the bid": [
            [chatkit.call("search", "s", query="scope")],
            [chatkit.call("propose_plan", "p", steps=["Write the summary", "Answer"], changes=[], findings="The customer wants a summary.")],
            [chatkit.call("summarise", "w", about="the bid"), chatkit.call("update_plan", "u", done=[1])],
            [f"Here is the summary.\n{SUMMARY}"],
        ],
        "Yes, go ahead.": [  # what the plan card's "Yes, proceed" sends
            [chatkit.call("edit_fact", "e", fact_id=number, text="The solicitation number is RFP 24-0031.", reason="The customer asked for it in full"),
             chatkit.call("update_plan", "v", done=[1])],
            ["Done: the solicitation number is written out in full."],
        ],
    })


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
    uvicorn.run(create_app(settings, services), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
