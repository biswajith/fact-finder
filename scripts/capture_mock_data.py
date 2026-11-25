"""Capture the API's JSON for the UI mocks, from the golden Durham bid, into web/mock/data/durham/.

The mocks run on this data, so they show only what the server can give. No model is called.

    env -u OPENAI_API_KEY uv run python scripts/capture_mock_data.py
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests" / "fixtures" / "golden")]

import load  # noqa: E402
from apikit import ScriptedModels, create_app, make_services, settings_for  # noqa: E402
from chatkit import ScriptedChat, call, planning  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fact_extractor.api.services import MupdfRenderer  # noqa: E402
from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402

OUT = ROOT / "web" / "mock" / "data" / "durham"
BASE = "/api/bids/durham"
ANSWER = "The City expects go-live in 2026 (see [{fact}]). The call and the RFP agree on the date, so no conflict is open for it."
DETAILS = 14  # facts saved with their full detail (the list rows already carry citations; the detail adds nothing else)


def save(name: str, body: object) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    text = re.sub(r"/tmp/[^\"/]+/runs", "runs", json.dumps(body, ensure_ascii=False, separators=(",", ":")))  # no temp folder in the data
    (OUT / f"{name}.json").write_text(text + "\n", encoding="utf-8")


def edit_and_chat(c: TestClient, ids: list[str], chat: ScriptedChat) -> None:
    """A few real edits (so the changes feed has rows) and one chat turn, all through the API."""
    first = c.get(f"{BASE}/facts/{ids[0]}").json()
    c.patch(f"{BASE}/facts/{ids[0]}", json={"text": first["text"].rstrip(".") + ", confirmed on the call.", "reason": "The customer said so on the call"}).raise_for_status()
    c.request("DELETE", f"{BASE}/facts/{ids[1]}", json={"reason": "Duplicate of another fact"}).raise_for_status()
    values = c.get(f"{BASE}/values").json()["values"]
    key = "meter-to-cash-module.users"  # the key of the buyer's two values (40 in the RFP, 60 on the call)
    c.put(f"{BASE}/values/{key}", json={"value": "60", "reason": "Confirmed by the buyer's project manager"}).raise_for_status()
    open_ = [x for x in c.get(f"{BASE}/conflicts").json() if x["status"] == "open"]
    if open_:
        c.post(f"{BASE}/conflicts/{open_[0]['id']}/resolve", json={"option": 0}).raise_for_status()
    golive = next(f["fact_id"] for f in c.get(f"{BASE}/facts", params={"q": "go-live", "limit": 5}).json()["items"][0]["facts"])
    # a fact outside any open conflict (the planner refuses to edit one that is waiting for a choice)
    listed = [f for it in c.get(f"{BASE}/facts", params={"limit": 100000}).json()["items"] for f in it["facts"]]
    users = next(f["fact_id"] for f in listed if f["key"] == "solicitation.number" and f["doc_no"] == 3 and f["status"] == "valid")
    chat.turns[:] = [
        [call("search", "a", query="go-live date")],
        [call("propose_plan", "b", steps=["Look up the go-live date", "Answer"], changes=[], findings=f"[{golive}] gives the date.")],
        [call("update_plan", done=[1])],
        [ANSWER.format(fact=golive)],
        [ANSWER.format(fact=golive)],  # the compose call that writes the final reply
        [call("propose_plan", "c", steps=[f"Change [{users}] to state the RFP number in full", "Answer"], changes=[{"op": "edit", "id": users}],
              findings=f"[{users}] gives the number in short form; the deal notes write it out.",
              assumed="You meant the RFP's own solicitation fact.")],
    ]
    c.post(f"{BASE}/chat", json={"message": "When is go-live?"}).read()
    c.post(f"{BASE}/chat", json={"message": "Write the solicitation number out in full"}).read()


def intake_plan(c: TestClient) -> None:
    """A fresh bid with the sample documents, confirmed, and what `POST /plan` says it would cost."""
    samples = ROOT / "web" / "mock" / "public" / "samples"
    c.post("/api/bids", json={"name": "Transit Hub CCTV", "customer": "Albany Transit Authority", "due": "2027-07-15"}).raise_for_status()
    bid = c.get("/api/bids").json()
    new = next(b for b in bid if b["name"] == "Transit Hub CCTV")["bid_id"]
    for f in sorted(samples.iterdir()):
        if f.suffix.lower() in (".pdf", ".docx", ".txt", ".md", ".xlsx"):
            c.post(f"/api/bids/{new}/documents", params={"name": f.name}, content=f.read_bytes())
    doc = c.get(f"/api/bids/{new}").json()
    save("intake-bid", doc)
    for d in doc["documents"]:
        c.patch(f"/api/bids/{new}/documents/{d['no']}", json={"confirmed": True})
    page = c.get(f"/api/bids/{new}/documents/7/pages/1.png")
    page.raise_for_status()
    (OUT / "page.png").write_bytes(page.content)
    save("intake-plan", c.post(f"/api/bids/{new}/plan", json={"votes": 3}).json())


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        runs = load.new_runs_copy(tmp)
        build(Bid(Layout(runs), "durham"))
        chat = ScriptedChat()  # its turns are written in `edit_and_chat`, once the facts it names are known
        app = create_app(settings_for(runs), make_services(runs, chat=chat, models=ScriptedModels(), renderer=MupdfRenderer(),
                                                           planning=planning("risky")))
        with TestClient(app) as c:
            def get(path: str, **params: object) -> object:
                r = c.get(path, params=params)
                r.raise_for_status()
                return r.json()

            save("bid", get(BASE))
            facts = get(f"{BASE}/facts", limit=100000)
            save("facts", facts)
            ids = [f["fact_id"] for it in facts["items"] for f in it["facts"]]  # type: ignore[index]
            save("fact-details", {i: get(f"{BASE}/facts/{i}") for i in ids[:DETAILS]})
            save("conflicts", get(f"{BASE}/conflicts"))
            save("values", get(f"{BASE}/values"))
            save("summaries", get(f"{BASE}/summaries"))
            dated = next(s for s in get(f"{BASE}/summaries")["sections"] if s["key"] == "dates")  # type: ignore[index]
            ids12 = [i for row in dated["rows"] for i in row["fact_ids"]][:12]
            save("timeline", get(f"{BASE}/timeline", fact_ids=",".join(ids12)))
            save("overview", get(f"{BASE}/overview"))
            save("overview-bid", get(f"{BASE}/overview", view="Bid"))
            save("overview-after-award", get(f"{BASE}/overview", view="After award"))
            save("report", get(f"{BASE}/report"))
            edit_and_chat(c, ids, chat)
            save("changes", get(f"{BASE}/changes"))
            sessions = get(f"{BASE}/chat/sessions")
            save("chat", get(f"{BASE}/chat"))
            save("chat-sessions", sessions)
            save("chat-session", get(f"{BASE}/chat/sessions/{sessions[0]['session_id']}") if sessions else {})  # type: ignore[index]
            intake_plan(c)
            save("bids", get("/api/bids"))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
