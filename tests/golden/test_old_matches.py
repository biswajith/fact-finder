"""The old code reproduces every golden fixture (phase 0 of the rewrite).

`tests/fixtures/golden/` holds what the old code produced for fixed inputs, captured before anything
was deleted or replaced (25f8f7c:docs/rewrite/steps/00-baselines.md section 2). Each fixture kind has one
`produce_<kind>()` function that runs the code under test and returns plain data, and one test that
compares it with the stored fixture. A later phase re-points a kind at the new code by editing its
`produce_` function (and, where the stored format differs, converting in `tests/fixtures/golden/load.py`);
the stored fixture does not change unless a difference is listed and justified.

No model is called: every call goes to a client that records the request and answers from a script.
`python tests/golden/capture.py` writes the fixtures from these same functions.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import hashlib
import itertools
import json
import re
import sys
import tempfile
from pathlib import Path
from unittest import mock


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tests" / "fixtures" / "golden"))

import load  # noqa: E402  (tests/fixtures/golden/load.py)
from conftest import ScriptedClient, sample_pages, task_name, who_answer  # noqa: E402

from fact_extractor import playbooks  # noqa: E402
from fact_extractor.chat.actingas import NO_ROLE  # noqa: E402
from fact_extractor.chat.prompt import COMPOSE_SHAPE_CHANGE  # noqa: E402
from fact_extractor.read import source_units  # noqa: E402
from fact_extractor.bid import group as bid_group  # noqa: E402
from fact_extractor.bid import pairs as bid_pairs  # noqa: E402
from fact_extractor.bid import relate  # noqa: E402
from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.ledger import Ledger, entries  # noqa: E402
from fact_extractor.ledger.entries import Remark  # noqa: E402
from fact_extractor.llm import OpenAIDecisionsClient  # noqa: E402
from fact_extractor.read import read_bytes  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402
from fact_extractor.extract import VERSION, Config, Job, classify, extract, speakers  # noqa: E402
from fact_extractor.extract import label  # noqa: E402
from fact_extractor.domain import ids  # noqa: E402
from fact_extractor.read import cut_pages, read, tag  # noqa: E402
from fact_extractor.domain.units import Document, Tagged, Unit  # noqa: E402
from fact_extractor import chat as C  # noqa: E402
from fact_extractor.chat import contents  # noqa: E402
from fact_extractor.chat import history, planprompts, prompt, tools  # noqa: E402
from fact_extractor.llm import Scripted, ToolCall  # noqa: E402
from fact_extractor.settings import Settings  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402

KINDS = ("tagging", "prompts", "ids", "bid_build", "replay", "extract", "chat_turn")

# Wall-clock fields: they differ on every run and say nothing about the output.
VOLATILE = {"seconds", "queue_seconds", "ttft_seconds", "model_seconds", "at", "undone_at", "generated_at", "created"}


# --- helpers ------------------------------------------------------------------------------------


def _default(o):
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return dataclasses.asdict(o)
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    if isinstance(o, Path):
        return o.name
    raise TypeError(f"cannot store {type(o).__name__}")


def _scrub(o):
    if isinstance(o, dict):
        return {k: _scrub(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [_scrub(v) for v in o]
    return o


def norm(obj):
    """Plain JSON data (what a fixture file holds): tuples as lists, dataclasses as dicts, no wall-clock fields."""
    return _scrub(json.loads(json.dumps(obj, default=_default, sort_keys=True)))


@contextlib.contextmanager
def frozen_ids():
    """Fixed IDs and time stamps for everything the workspace and the chat write."""
    counter = itertools.count(1)

    def new_id(prefix: str, hex_len: int = 8) -> str:
        return f"{prefix}{next(counter):0{hex_len}x}"

    with contextlib.ExitStack() as stack:
        for mod in (entries,):
            stack.enter_context(mock.patch.object(mod, "new_id", new_id))
            stack.enter_context(mock.patch.object(mod, "now", lambda: "2026-01-01T00:00:00Z"))
        yield


def request_body(r) -> dict:
    return {"system": r.system, "document": r.document, "task": r.task, "effort": r.effort,
            "max_output_tokens": r.max_output_tokens, "cache_key": r.cache_key}


def bodies(requests) -> list[dict]:
    return sorted((request_body(r) for r in requests), key=lambda b: (b["task"], b["system"], b["document"]))


class Recorder:
    """Stands in for OpenAIDecisions: records each request, answers every question with a fixed answer."""

    def __init__(self, probability: float = 0.9, choice: str | None = None) -> None:
        self.requests: list[dict] = []
        self.probability, self.choice = probability, choice

    async def ainvoke(self, request):
        from langchain_openai.decisions import ChoiceAnswer, DecisionResponse, PredicateAnswer, Usage

        self.requests.append({
            "input": [m.content for m in request["input"]],
            "questions": {k: {"type": type(q).__name__, "instructions": q.instructions,
                              "choices": sorted(getattr(q, "choices", None) or [])}
                          for k, q in request["questions"].items()},
        })
        answers = {}
        for k, q in request["questions"].items():
            if self.choice is not None:
                choices = list(q.choices)
                probs = {c: (0.9 if c == self.choice else 0.1 / (len(choices) - 1)) for c in choices}
                answers[k] = ChoiceAnswer(type="choice", choice=self.choice, probabilities=probs, confidence=0.9)
            else:
                answers[k] = PredicateAnswer(type="predicate", probability=self.probability)
        return DecisionResponse(model="gpt-6-luna", answers=answers, usage=Usage(input_tokens=10))


def durham(tmp) -> Path:
    """The Durham bid and its results in the new layout (converted by `load`); returns the runs root."""
    return load.new_runs_copy(tmp)


def durham_bid(tmp) -> Bid:
    return Bid(Layout(durham(tmp)), "durham")


# --- tagging -----------------------------------------------------------------------------------


ULSTER_PDF = "RFP-UC26-039 ACTUARIAL SERVICES FOR ULSTER COUNTY SELF INSURANCE PLAN.pdf"
ORACLE_PDF = "RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1.pdf"
TAGGED_PDFS = (ULSTER_PDF, ORACLE_PDF)


def _tag_files() -> list[Path]:
    return [*(REPO / name for name in TAGGED_PDFS), *sorted(p for p in (REPO / "examples" / "multi-doc").iterdir() if p.is_file())]


def produce_tagging() -> dict:
    """`tag` text, anchors and page count of the two RFP PDFs and every examples/multi-doc file, through
    the new readers (`read.read` and `read.tag`)."""
    out = {}
    for p in _tag_files():
        tagged = tag(read(p, p.stem))
        out[p.name] = {"tag": tagged.text, "pages": tagged.pages,
                       "anchors": [{"doc_id": tagged.doc_id, **dataclasses.asdict(u)} for u in tagged.anchors.values()]}
    return norm(out)


# --- the scripted extraction -------------------------------------------------------------------

FAST = Config(backoff_base=0, warmup_timeout=1)
LABELS = {
    "p1.1": "B", "p1.2": "S", "p1.3": "D", "p1.4": "D",
    "p2.1": "R", "p2.2": "R|risk", "p2.3": "R|post-award", "p2.t1r1": "=", "p2.t1r2": "R",
    "p3.1": "S", "p3.2": "X+D",
}
STATEMENTS = {
    "p1.3": "Proposals due: 2027-03-03 17:00 Eastern",
    "p2.1": "Support 900 concurrent users",
    "p2.2": "Provide 24/7 support",
}
CHECK = "Q|Due 2027-03-03 vs 2027-03-05|p1.3,p3.2|\nEND|1\n"
BRIEF = "Buyer|The City of Springfield|1\nScale|900 users|1\nWhy|not stated|\nEND|7\n"


def scripted_client() -> ScriptedClient:
    def handler(req):
        kind = task_name(req)
        if kind == "CHECK":
            return CHECK
        if kind == "XREF":
            return "END|0\n"
        if kind == "GROUP":
            return "END|0\n"
        if kind == "BRIEF":
            return BRIEF
        ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
        table = LABELS if kind == "LABEL" else STATEMENTS
        return "\n".join(f"{i}|{table.get(i, '-')}" for i in ids) + f"\nEND|{len(ids)}\n"

    return ScriptedClient(handler)


def _extract():
    doc = tag(cut_pages("rfp-001", sample_pages()))
    client = scripted_client()
    res = asyncio.run(extract(doc, playbooks.load("rfp"), client, job=Job("d", FAST, "r1")))
    return doc, client, res


def produce_extract() -> dict:
    """One scripted `extract.pipeline.extract` on a small tagged document: its facts, report and the rest of the result."""
    doc, _client, res = _extract()
    return norm({"doc": {"doc_id": doc.doc_id, "tag": doc.text}, "run_id": res.run_id, "facts": res.facts,
                 "report": res.report, "labels": res.labels, "held_refs": res.held_refs,
                 "section_units": res.section_units})


# --- prompt bodies -----------------------------------------------------------------------------


def _tagged(doc_id: str, *rows) -> Tagged:
    units = tuple(Unit(i, k, t, 1, "1", "") for i, k, t in rows)
    return tag(Document(doc_id, units, 1))


def _relate_bodies() -> dict:
    rfp = _tagged("RFP", ("p1.1", "sentence", "Proposals are due June 10, 2026."), ("p1.2", "sentence", "Vendors must carry insurance."))
    add = _tagged("ADD1", ("p1.1", "sentence", "The proposal due date is changed to June 24, 2026."),
                  ("p1.2", "sentence", "Section 3.15 of the RFP is deleted."), ("p1.3", "sentence", "Nothing else is changed."))
    earlier_facts = [{"fact_id": "f_rfp_p1.1", "doc_id": "RFP", "category": "D", "text": "Proposals due June 10, 2026",
                      "citations": [{"id": "p1.1"}]}]
    client = ScriptedClient(lambda r: "d2:p1.1|REPLACES|d1:p1.1\nd2:p1.2|NONE|\nd2:p1.3|NONE|\nEND|3\n")
    pb = playbooks.load("change-addendum")
    job = relate.Relating(add, 2, pb, [relate.Earlier(1, rfp, earlier_facts)])
    asyncio.run(relate.relate(job, client, FAST))
    return {"input": {"earlier": [rfp.text], "document": add.text, "playbook": pb.key},
            "requests": bodies(client.requests)}


def _call_bodies(tmp) -> dict:
    bid = durham_bid(tmp)
    m = bid.manifest()
    call = m.documents[0].to_json()
    notes = m.documents[1].to_json()
    out = {}
    # WHO: who speaks each line of the Durham call transcript
    doc = tag(read_bytes((REPO / "examples/multi-doc/durham-call-2024-07-24.txt").read_bytes(),
                         "durham-call-2024-07-24.txt", "durham-call-2024-07-24"))
    client = ScriptedClient(who_answer)
    voices = asyncio.run(speakers.find_voices(doc, client))
    out["WHO"] = {"input": {"document": "examples/multi-doc/durham-call-2024-07-24.txt"}, "voices": voices,
                  "requests": bodies(client.requests)}
    # SPEAKERS: which side each person is on
    info = {"speakers": [{k: s.get(k, "") for k in ("id", "name", "organisation", "title", "note", "email")}
                         for s in call["speakers"]]}
    ctx = {"bid_name": "Durham", "team": ["Sam Whitfield"], "buyer_names": ["City of Durham"],
           "other_documents": [notes["doc_id"]]}
    opening = speakers.opening_text(list(doc.anchors.values()))
    answer = "\n".join(f"{s['id']}|BUYER|City of Durham|-|says so" for s in info["speakers"]) + f"\nEND|{len(info['speakers'])}\n"
    client = ScriptedClient(lambda r: answer)
    got = asyncio.run(speakers.by_model(info, opening, ctx, client=client))
    out["SPEAKERS"] = {"input": {"info": info, "context": ctx, "opening": opening}, "answer": got,
                       "requests": bodies(client.requests)}
    # CLASSIFY: what kind of document, from the start of the deal notes
    data = (REPO / "examples/multi-doc/durham-deal-notes.md").read_bytes()
    first = classify.first_text(source_units(data, "durham-deal-notes.md"))
    rules = classify.by_rules("durham-deal-notes.md", data)
    client = ScriptedClient(lambda r: "deal-notes|-|2024-07-24\n")
    got = asyncio.run(classify.by_model("durham-deal-notes.md", first, client, rules=rules))
    out["CLASSIFY"] = {"input": {"file_name": "durham-deal-notes.md", "first_text": first, "rules": rules},
                       "answer": got, "requests": bodies(client.requests)}
    return out


def _bid_bodies(tmp) -> dict:
    """The bid-level GROUP call and the pair check (consistency checker), over the built Durham facts."""
    bid = durham_bid(tmp)
    facts = build(bid)
    out = {}
    client = ScriptedClient(lambda r: "END|0\n")
    asyncio.run(bid_group.group_bid(facts, bid.bid_id, client, cfg=FAST))
    out["GROUP"] = {"input": {"bid": "durham", "facts": len(facts)}, "requests": bodies(client.requests)}
    found = bid_pairs.pairs(facts)
    rec = Recorder()
    answers = asyncio.run(bid_pairs.check_pairs(found, facts, OpenAIDecisionsClient("m", invoker=rec)))
    out["PAIRS"] = {"input": {"bid": "durham", "pairs": [p.to_json() for p in found]},
                    "answers": {k: v["probability"] for k, v in answers.items()},
                    "requests": sorted(rec.requests, key=lambda r: json.dumps(r, sort_keys=True))}
    rec = Recorder()
    related = [f for f in facts if f["category"] == "D"][:2]
    asyncio.run(bid_pairs.ask(OpenAIDecisionsClient("m", invoker=rec), "The buyer moved the bid deadline to March 20", related))
    out["CONSISTENCY"] = {"input": {"new": "The buyer moved the bid deadline to March 20", "related": [f["fact_id"] for f in related]},
                          "requests": rec.requests, "depends": bid_pairs.DEPENDS}
    return out


def _feedback_bodies() -> dict:
    rec = Recorder(choice="approve")
    judge = C.Judge(OpenAIDecisionsClient("m", invoker=rec))
    fb = asyncio.run(judge.judge("RECENT CONVERSATION\n(none)", "Plan:\n1. Change the due date in [f_x]", "yes, go ahead"))
    return {"input": {"context": "RECENT CONVERSATION\n(none)", "plan": "Plan:\n1. Change the due date in [f_x]", "reply": "yes, go ahead"},
            "verdict": fb.verdict, "requests": rec.requests,
            "instructions": {"feedback": planprompts.FEEDBACK_INSTRUCTIONS, "choices": list(planprompts.FEEDBACK_CHOICES)}}


def _wire_example() -> dict:
    """What the OpenAI client would send for one request: the model, messages and parameters."""
    from fact_extractor.llm import OpenAIClient, Request

    seen = {}

    class Stream:
        def __aiter__(self):
            return self

        async def __anext__(self):
            raise StopAsyncIteration

    class Completions:
        async def create(self, **kw):
            seen.update(kw)
            return Stream()

    c = OpenAIClient(model="m", api_key="not-a-key")
    c.client = type("C", (), {"chat": type("Ch", (), {"completions": Completions()})()})()
    asyncio.run(c.complete(Request("SYSTEM", "DOCUMENT", "TASK X", "low", 123, "key-1"), lambda _t: None))
    return seen


def produce_prompts() -> dict:
    """The exact request of every call kind, with the input that produced it."""
    _doc, client, _res = _extract()
    first = {k: [b for b in bodies(client.requests) if task_name_of(b) == k]
             for k in ("LABEL", "STATE", "CHECK", "XREF")}  # no GROUP or BRIEF per document any more
    out = {k: {"input": {"document": "tests/conftest.py sample_pages, scripted as tests/golden/test_old_matches.py"},
               "requests": v} for k, v in first.items()}
    out["RELATE"] = _relate_bodies()
    with tempfile.TemporaryDirectory() as tmp:
        out.update(_call_bodies(Path(tmp)))
    with tempfile.TemporaryDirectory() as tmp:
        bid_part = _bid_bodies(Path(tmp))
    out["BID_GROUP"], out["BID_PAIRS"], out["CONSISTENCY"] = bid_part["GROUP"], bid_part["PAIRS"], bid_part["CONSISTENCY"]
    out["FEEDBACK"] = _feedback_bodies()
    out["WIRE"] = _wire_example()
    return norm(out)


def task_name_of(body: dict) -> str:
    return body["task"].split("\n", 1)[0].removeprefix("TASK ").strip()


class RecordingCompletion:
    """A CompletionModel the chat turn never asks (it only holds the place of the app's)."""

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        raise AssertionError("the chat turn asked the completion model")


# --- IDs ----------------------------------------------------------------------------------------


def produce_ids() -> dict:
    """fact, relation, document-conflict, group and pair IDs for fixed inputs, from `domain.ids`."""
    facts = [{"fact_id": ids.fact_id(d, u), "text": t, "doc_id": d} for d, u, t in (
        ("rfp", "p1.1", "Proposals due 2027-03-03"), ("rfp", "p2.3", "Support 24/7"),
        ("add1", "p1.1", "Proposals due 2027-03-10"), ("add1", "p1.2", "Support 8/5"))]
    groups = [{"fact_id": f["fact_id"], "text": f["text"], "group_id": "", "group_kind": "", "group_title": ""} for f in facts]
    # the second group takes a fact the first one holds (the later group wins), as units.apply_groups does
    for kind, title, members in (("list", "Related", groups[:2]), ("list", "Related statements", groups[2:3] + groups[:1])):
        gid = ids.group_id("doc", kind, (m["fact_id"] for m in members))
        for m in members:
            m.update({"group_id": gid, "group_kind": kind, "group_title": title})
    return norm({
        "fact_id": {f"{d}|{u}": ids.fact_id(d, u) for d, u in (("rfp", "p1.1"), ("rfp", "p2.3"), ("add1", "p1.1"), ("D 1", "p10.t3r2"))},
        "relation_id": {k: _relation(ids, k) for k in (
            "add1|p1.1|REPLACES|rfp|p1.1", "add1|p1.2|REMOVES|rfp|p2.3", "notes|p1.1|CONFIRMS|call|p4.2")},
        "document_conflict_id": {k: ids.conflict_id(k.split(",")[:-1], k.split(",")[-1]) for k in (
            f"{facts[0]['fact_id']},{facts[2]['fact_id']},replaced", f"{facts[1]['fact_id']},{facts[3]['fact_id']},disagrees",
            f"{facts[2]['fact_id']},{facts[0]['fact_id']},replaced")},
        "group_id": [{"fact_id": g["fact_id"], "group_id": g["group_id"], "kind": g["group_kind"], "title": g["group_title"]} for g in groups],
        "pair_id": [_pair(ids, facts[0], facts[2], "same-value"), _pair(ids, facts[1], facts[3], "depends", facts[0]["fact_id"])],
    })


def _relation(ids_module, key: str) -> str:
    from_doc, from_unit, kind, to_doc, to_unit = key.split("|")
    return ids_module.relation_id((from_doc, from_unit), kind, (to_doc, to_unit))


def _pair(ids_module, old: dict, new: dict, reason: str, replaced: str = "") -> dict:
    return {"id": ids_module.pair_id(old["fact_id"], new["fact_id"], reason), "reason": reason, "old": old["fact_id"],
            "new": new["fact_id"], "replaced": replaced}


# --- the Durham bid ----------------------------------------------------------------------------


def produce_bid_build() -> dict:
    """`bid.build` on the converted Durham bid: the facts, conflicts and report it writes."""
    with tempfile.TemporaryDirectory() as tmp:
        bid = durham_bid(tmp)
        facts = build(bid)
        read = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
        return norm({"facts": facts, "conflicts": read(bid.paths.conflicts), "report": read(bid.paths.report)})


def _first(seq, pred):
    return next(x for x in seq if pred(x))


def produce_replay() -> dict:
    """The old workspace replay after a scripted ledger: edit, delete, add, undo, raise, resolve,
    reopen, set_value, reject_relation, ungroup. Effective facts, conflicts, values and the changes feed."""
    with tempfile.TemporaryDirectory() as tmp, frozen_ids():
        bid = durham_bid(tmp)
        build(bid)
        ws = Ledger(bid)
        live = [f for f in ws.state().facts if f["category"] == "D" and f["doc_no"] == 3 and not f["deleted"]]
        edit_id, delete_id, other_id, extra_id = (f["fact_id"] for f in live[:4])
        ws.edit_fact(edit_id, {"text": "RFP issued: 2024-05-10; proposals due: 2024-06-17.", "flags": ["mandatory"]}, "the buyer moved it")
        ws.delete(delete_id, "not a date")
        added = ws.add({"category": "D", "text": "The buyer will answer questions by 2024-05-31.", "citation_ids": []},
                       source="chat", reason="said on the call")
        undo_target = ws.edit_fact(extra_id, {"note": "check with the buyer"}, "a note")["corrections"][-1]
        ws.undo(undo_target)
        raised = ws.raise_conflict(
            "Two dates for questions", "Two facts give different dates.", [other_id, added["fact_id"]],
            options=[{"label": "The added date applies", "changes": [{"op": "delete", "fact_id": other_id}]},
             {"label": "Both are true", "changes": []}])
        ws.resolve(raised["id"], option=0, remark=Remark("the added one applies"))
        ws.reopen(raised["id"])
        ws.resolve(raised["id"], option=1)
        value = ws.state().values[0]
        ws.set_value(value["key"], "a custom value", kind="decision", reason="the customer chose")
        rel = _first([(f, r) for f in ws.state().facts for r in f.get("relations") or []], lambda x: True)[1]
        ws.reject_relation(rel["id"], reason="not the same thing")
        gid = _first(ws.state().facts, lambda f: f.get("group_id"))["group_id"]
        ws.ungroup(gid, reason="not one point")
        state = ws.state()
        return norm({"facts": state.facts, "conflicts": state.conflicts, "values": state.values,
                     "changes": ws.corrections(), "ledger": ws.log()})


# --- one chat turn -----------------------------------------------------------------------------


class StubJudge:
    """The feedback judge of a turn that is never answered a plan (no model)."""

    async def judge(self, context, plan, reply):
        raise AssertionError("no plan was waiting")


def chat_calls(model: Scripted) -> list[dict]:
    """Every call the chat model was given, as the golden fixture keeps it: messages, the names of the tools, the keywords."""
    return [{"messages": list(c.messages), "tools": [t["function"]["name"] for t in c.tools], "cache_key": c.cache_key,
             "allow_tools": c.allow_tools, "effort": c.effort} for c in model.chat_calls]


def produce_chat_turn() -> dict:
    """One scripted plan-mode chat turn on the Durham bid: look up, propose a plan that lists one edit,
    carry it out, and write the reply. The events, the stored reply, the tool calls and every model call."""
    with tempfile.TemporaryDirectory() as tmp, frozen_ids():
        bid = durham_bid(tmp)
        build(bid)
        ws = Ledger(bid)
        target = _first(ws.state().facts, lambda f: f["category"] == "D" and f["doc_no"] == 3 and "proposals due" in f["text"])
        call = lambda cid, name, **a: ToolCall(cid, name, json.dumps(a))  # noqa: E731
        model = Scripted(chat_turns=[
            [call("c1", "search", query="proposals due date")],
            [call("c2", "propose_plan", kind="do", steps=[f"Read [{target['fact_id']}]", f"Change the due date in [{target['fact_id']}]", "Answer"],
                  findings=f"[{target['fact_id']}] gives the due date",
                  changes=[{"op": "edit", "id": target["fact_id"]}], assumed="")],
            [call("c3", "edit_fact", fact_id=target["fact_id"], text="RFP issued: 2024-05-10; proposals due: 2024-06-17.",
                  values_removed=True, reason="the buyer moved it")],
            ["The due date is now 2024-06-17."],  # the draft after the last tool round
            ["Done: proposals are now due 2024-06-17."],  # the composed reply
        ])
        agent = C.Agent(ws, ModelHolder(RecordingCompletion()), model, C.Planning(StubJudge(), "never"), None, Settings())  # the recording ran at once; an edit of the buyer's text now waits (9.19)

        async def go():
            return [e async for e in C.chat(agent, "The proposals are now due June 17, 2024")]

        events = asyncio.run(go())
        done = events[-1]["message"]
        calls = chat_calls(model)
        for c in calls:  # the key hashes the bid's folder, which is a scratch folder here
            if c["cache_key"] == history.cache_key(bid.folder):
                c["cache_key"] = "<fxchat- and a hash of the run folder and the system prompt>"
        specs = {"TOOL_SPECS": tools.TOOL_SPECS, "LISTED_TOOL_SPECS": tools.PLAN_TOOL_SPECS}
        return norm({
            "input": {"bid": "durham", "mode": "plan", "ask": "risky", "message": "The proposals are now due June 17, 2024",
                      "target": target["fact_id"]},
            "events": events, "tool_calls": done["tools"], "reply": done,
            "model_calls": calls, "tool_specs": specs,
            "system_prompt": prompt.system_prompt(), "state_message": prompt.state_message(ws.state()),
            "edited": ws.state().get(target["fact_id"])["text"], "ledger": ws.log(),
        })


# --- the tests ---------------------------------------------------------------------------------


def check(kind: str, produced) -> None:
    stored = load.read(kind)
    assert produced == stored, f"the code no longer reproduces golden fixture {kind!r}"


# --- what changed on purpose in phase 2 (25f8f7c:docs/rewrite/steps/03-extract.md) -------------------------


def as_extracted_now(stored: dict, now: dict) -> dict:
    """The stored `extract` fixture with the allowed differences applied, so that it must equal what the pipeline gives:
    - a fact's `source_call` is now `origin`;
    - there are no GROUP and BRIEF calls (they moved out of the per-document extraction), so the calls of the report,
      its token total and its `summaries`, `groups` and `facts_in_groups` are gone;
    - the report names the new pipeline version (`extract.VERSION`), and its calls count the longer system prompt of x-8;
    - LABEL asks for the names each unit mentions, and the answers recorded have none. Its task is longer, so the scripted
      model counts more input tokens for each LABEL call and the cache hit moves: those two are taken from `now` (the bytes of
      the LABEL task are checked in tests/extract/test_prompt_bytes.py)."""
    out = json.loads(json.dumps(stored))
    for f in out["facts"]:
        f["origin"] = f.pop("source_call")
    rep = out["report"]
    rep["calls"] = [c for c in rep["calls"] if c["kind"] not in ("group", "brief")]
    rep["output_tokens"] = sum(c["usage"]["output_tokens"] for c in rep["calls"])
    for key in ("summaries", "groups", "facts_in_groups"):
        del rep[key]
    rep["pipeline"] = VERSION
    rep["statements_refused"] = now["report"]["statements_refused"]  # new in x-6: pinned in tests/extract/test_state.py
    for c, c_now in zip(rep["calls"], now["report"]["calls"]):
        if c["kind"] in ("label", "state"):
            c["usage"]["input_tokens"] = c_now["usage"]["input_tokens"]
        c["usage"]["cached_tokens"] = c_now["usage"]["cached_tokens"]  # x-8: the shared system prompt is longer (`_ROLE_WORDS`)
        if c["kind"] in ("check", "xref"):
            c["usage"]["input_tokens"] = c_now["usage"]["input_tokens"]
    rep["cache_hit_calls_2_to_n"] = now["report"]["cache_hit_calls_2_to_n"]
    return out


# The intended differences of x-2 (extract/pipeline.py VERSION): a keyed LABEL task asks for the names each unit mentions,
# and the chat has the `about` tool and rule 14 that says when to call it.
_LABEL_KEYED = re.compile(r"(Line format: ID\|LABEL\|flags\|key=value)(\\n.*?)(\\nRead each unit with the units around it)")


def with_names(dumped: str) -> str:
    """A JSON text of recorded requests with every keyed LABEL task as it is asked now."""
    rules = json.dumps(label.mention_rules())[1:-1]
    return _LABEL_KEYED.sub(lambda m: f"{m[1]}|mentions{m[2]}\\n{rules}{m[3]}", dumped)


# The intended difference of x-6: a STATE line names the other units its statement took something from.
_STATE_NAMES = ("If the statement takes a figure, a name or a condition from another unit, write that unit's ID after the "
                "statement, several separated by commas. Otherwise write nothing after it.")


def with_statement_ids(dumped: str) -> str:
    """A JSON text of recorded requests with every STATE task as it is asked now."""
    dumped = dumped.replace("Line format: ID|statement\\n", "Line format: ID|statement|IDs\\n")
    return dumped.replace("state the whole point the two make together.\\n", f"state the whole point the two make together.\\n{_STATE_NAMES}\\n")


# The intended difference of x-8 (DECISIONS 2.23): an RFP playbook says what a `==` line is, and the category words say what an
# item of a list that names the proposal's parts and a line of a price form are.
_ROLE_WORDS = (
    ("for example [p12.4]. A second message", "for example [p12.4]. A line that starts with `==` is not a unit: it names a block of the "
     "document and what that block is for, and it gets no line in any answer. A second message"),
    ("a deadline, a required action, or a risk.", "a deadline, a required action, or a risk. A line of a price form (a return form whose "
     "lines are priced) is a C fact."),
    ("what a section or an answer must say is an R fact.", "what a section or an answer must say is an R fact. An item of a list in a "
     "block that names the proposal's parts is an S fact (a part of the proposal), even when it names a topic to cover; a sentence under "
     "such an item that says what to write is an R fact."),
)


# The intended difference of the key rules of 2026-12-07 (DECISIONS 8.1): the thing of a key is the most specific part, values
# of different things never share a key, and a standard key is used only for a value of the whole thing.
_KEY_WORDS = (
    (". Two statements of the same value must get the same key",
     ". The thing is the most specific part the value applies to: a part, section, item, form, module, site, phase, lot or role "
     "takes its own name as the thing, for example warehouse-module.users. Two statements of the same value must get the same key"),
    ("a speaker or a source in the key. Use one of these keys when it fits: ",
     "a speaker or a source in the key. Values of different things never share a key, even when they measure the same kind of "
     "quantity. Use one of these keys only when the value is of the whole thing the key names: "),
    (" Otherwise make one the same way. A value of one module, site, phase, lot or role takes that name as its thing, for example "
     "warehouse-module.users.", " Otherwise make one the same way."),
    ("or a different figure for it, use that key: ",
     "or a different figure for the same thing, use that key; a value of another thing gets a key of its own: "),
)


def with_key_words(dumped: str) -> str:
    """A JSON text of recorded requests with the key rules of LABEL as they are asked now (see `_KEY_WORDS`)."""
    for old, new in _KEY_WORDS:
        dumped = dumped.replace(old, new)
    return dumped


# The intended difference of the flag `example` (2026-12-07, DECISIONS 3.16; pipeline x-9): the buyer playbooks offer it, with
# its test, after the other flags.
_EXAMPLE_FLAG = ("example: the unit is a worked example, a sample answer, or an illustration that shows how to follow a rule "
                 "stated elsewhere; by itself it asks nothing of the bidder. Test: with the unit removed, would the bidder still "
                 "know everything they must do, and does the unit only show sample figures, names or answers? Then it is an "
                 "example. An example is never a continuation of the rule it illustrates: give it the category of that rule and "
                 "the flag example. A rule that only mentions an example in passing is not an example.")


def with_example_flag(dumped: str) -> str:
    """A JSON text of recorded requests with the flag `example` in a buyer playbook's flag list and flag rules."""
    dumped = dumped.replace("comma-separated list of: post-award, risk, unclear. Decide",
                            "comma-separated list of: post-award, risk, unclear, example. Decide")
    return dumped.replace("out of date on the point.\\n\\nJudge every unit by",
                          f"out of date on the point.\\n- {_EXAMPLE_FLAG}\\n\\nJudge every unit by")


# The intended difference of the sides of a contradiction (2026-12-13): a CHECK line gives each side's words and its units.
_CHECK_LINE = "Q|side 1 vs side 2, in under 30 words|ID of side 1,ID of side 2|\\n"
_CHECK_SIDES = (
    "Q|what disagrees, in under 30 words|side 1 in under 15 words|IDs of side 1|side 2 in under 15 words|IDs of side 2|\\n"
    "A side is one position the RFP takes. Give two or more sides. Under each side list, comma-separated, every unit that "
    "states it, and at least one. Cite only units that state a side; leave out a unit that states none.\\n"
    "Example: Q|The proposal due date is given twice|Due 1 June|p1.4,p2.3|Due 15 June|p5.2|\\n")


def with_check_sides(dumped: str) -> str:
    """A JSON text of recorded requests with the CHECK task asking for sides."""
    return dumped.replace(_CHECK_LINE, _CHECK_SIDES)


def with_role_words(dumped: str) -> str:
    """A JSON text of recorded requests with the playbook words of x-8 (the input sentence is only in the RFP playbooks)."""
    for old, new in _ROLE_WORDS:
        dumped = dumped.replace(old, new)
    return dumped


def with_cache_keys(obj):
    """Every recorded request with the cache key its system prompt and document give now (`extract.pipeline._cache_key`)."""
    if isinstance(obj, dict):
        out = {k: with_cache_keys(v) for k, v in obj.items()}
        if str(out.get("cache_key")).startswith("fx-") and "system" in out and "document" in out:
            out["cache_key"] = "fx-" + hashlib.sha256((out["system"] + out["document"]).encode()).hexdigest()[:24]
        return out
    return [with_cache_keys(v) for v in obj] if isinstance(obj, list) else obj


def _with_about(obj):
    """Every recorded tool list (of specs, or of names) with `about` after `get_values`, and the read tools a plan's
    exploring step names with it too."""
    if isinstance(obj, dict):
        return {k: _with_about(v) for k, v in obj.items()}
    if isinstance(obj, str):
        return obj.replace("search, get_fact, get_values, list_conflicts", "search, get_fact, get_values, about, list_conflicts")
    if not isinstance(obj, list):
        return obj
    out = [_with_about(v) for v in obj]
    names = [v.get("function", {}).get("name") if isinstance(v, dict) else v for v in out]
    if "get_values" in names and "about" not in names:
        spec = tools.spec_of(tools.BY_NAME["about"]) if isinstance(out[0], dict) else "about"
        out.insert(names.index("get_values") + 1, spec)
    return out


def _with_summarise(obj):
    """Every recorded tool list (of specs, or of names) with `summarise` after `generate_summary`, and the read tools an
    exploring step names with it too (DECISIONS 9.36)."""
    if isinstance(obj, dict):
        return {k: _with_summarise(v) for k, v in obj.items()}
    if isinstance(obj, str):
        return obj.replace("get_summary, facts_not_in_summary)", "get_summary, facts_not_in_summary, summarise)")
    if not isinstance(obj, list):
        return obj
    out = [_with_summarise(v) for v in obj]
    names = [v.get("function", {}).get("name") if isinstance(v, dict) else v for v in out]
    if "generate_summary" in names and "summarise" not in names:
        spec = tools.spec_of(tools.BY_NAME["summarise"]) if isinstance(out[0], dict) else "summarise"
        out.insert(names.index("generate_summary") + 1, spec)
    return out


def with_about(stored: dict) -> dict:
    """A recorded chat with the tools and rules added since: `about` and rule 14, then `summarise` and rule 15, rule 11
    naming speakers, then the compliance matrix's tools and rule 16 (`_with_matrix`), then `chart` and rules 17 and 18, then `table` and rule 19
    (`_with_chart`)."""
    rules = {n: json.dumps(prompt.SYSTEM_PROMPT.split(f"\n{n}. ", 1)[1].split("\n", 1)[0])[1:-1] for n in (14, 15)}
    text = json.dumps(_with_summarise(_with_about(stored)))
    end13 = "asks for that record to be changed.\\n"
    assert end13 in text
    text = text.replace(end13, f"{end13}14. {rules[14]}\\n15. {rules[15]}\\n")
    source_rule = "Do not copy source text yourself."  # and since pictures: a source marker on a picture fact shows it
    shown = json.dumps(prompt.SYSTEM_PROMPT.split(source_rule, 1)[1].split("\n", 1)[0])[1:-1]
    text = text.replace(source_rule + "\\n", source_rule + shown + "\\n")
    said = "for a call, which side was speaking."  # rule 11 names each speaker, and never from another fact (7.34)
    now = prompt.SYSTEM_PROMPT.split("for a call, ", 1)[1].split(" Describe a document", 1)[0]
    text = text.replace(said, "for a call, " + json.dumps(now)[1:-1])
    return _with_chart(_with_matrix(json.loads(text)))


MATRIX_TOOLS = ("get_matrix", "place_matrix_rows", "answer_matrix_rows", "exclude_matrix_rows")
_RULE16 = "\n16. " + prompt.SYSTEM_PROMPT.split("\n16. ", 1)[1].split("\n", 1)[0]
# The plan's changes may name matrix rows, and the plan prompts and the judge's setting say so.
_MATRIX_NOW = (
    ("\n\nFact categories:", _RULE16 + "\n\nFact categories:"),
    ("facts_not_in_summary, summarise)", "facts_not_in_summary, summarise, get_matrix)"),
    ("(op edit or delete, with its fact ID) and every conflict you will resolve (op resolve, with the conflict ID), and "
     "nothing you will only read.",
     "(op edit or delete, with its fact ID), every conflict you will resolve (op resolve, with the conflict ID), every "
     "compliance matrix row you will place, answer or mark not a requirement (op matrix, with the row ID), and nothing "
     "you will only read."),
    ("raise or resolve a conflict, read or rebuild summaries.",
     "raise or resolve a conflict, read or rebuild summaries, read the compliance matrix and place, answer or exclude "
     "its rows."),
    ("the fact ID, or the conflict ID for resolve", "the fact ID, the conflict ID for resolve, or the matrix row ID for matrix"),
    ("every fact the plan will edit or delete and every conflict it will resolve; empty when it changes nothing.",
     "every fact the plan will edit or delete, every conflict it will resolve and every matrix row it will place, "
     "answer or exclude; empty when it changes nothing."),
)


def _with_matrix(obj):
    """Every recorded tool list with the matrix tools after `summarise`, and the texts as `_MATRIX_NOW` has them."""
    if isinstance(obj, dict):
        return {k: _with_matrix(v) for k, v in obj.items()}
    if isinstance(obj, str):
        for old, new in _MATRIX_NOW:
            obj = obj.replace(old, new)
        return obj
    if not isinstance(obj, list):
        return obj
    if obj == ["edit", "delete", "resolve"]:
        return [*obj, "matrix"]
    out = [_with_matrix(v) for v in obj]
    names = [v.get("function", {}).get("name") if isinstance(v, dict) else v for v in out]
    if "summarise" in names and "get_matrix" not in names:
        at = names.index("summarise") + 1
        out[at:at] = [tools.spec_of(tools.BY_NAME[n]) if isinstance(out[0], dict) else n for n in MATRIX_TOOLS]
    return out


_RULE3_ADDED = " When the customer shows" + prompt.SYSTEM_PROMPT.split("say which facts you updated. When the customer shows", 1)[1].split("\n", 1)[0]
_ANSWER_ONLY_ADDED = " When the message only asks" + planprompts.EXPLORE_PROMPT.split("you do not need to find the answer yet. When the message only asks", 1)[1].split("\n", 1)[0]
_SEARCH_ADDED = tools.BY_NAME["search"].description.split("Search the labelled text of the whole document.", 1)[1].split(" Each hit", 1)[0]
_GET_FACT_ADDED = tools.BY_NAME["get_fact"].description.split("and any open conflict (conflicts).", 1)[1]
_COMPOSE_ADDED = prompt.COMPOSE_INSTRUCTION.split("which sources disagree", 1)[1].split(" Leave out", 1)[0]
_RULE17 = "\n17. " + prompt.SYSTEM_PROMPT.split("\n17. ", 1)[1].split("\n", 1)[0]
_RULE18 = "\n18. " + prompt.SYSTEM_PROMPT.split("\n18. ", 1)[1].split("\n", 1)[0]  # replaced facts (DECISIONS 9.27)
_RULE19 = "\n19. " + prompt.SYSTEM_PROMPT.split("\n19. ", 1)[1].split("\n", 1)[0]  # tables
_SEARCH_MAP = tools.BY_NAME["search"].description.split("In a bid, source says which document a fact is from and, for a call, who was speaking.", 1)[1]
_RULE20 = "\n20. " + prompt.SYSTEM_PROMPT.split("\n20. ", 1)[1].split("\n", 1)[0]  # read the section the contents point to
_TABLE_FORM_ADDED = " When the customer asks for a table" + prompt.ANSWER_FORM.split(" When the customer asks for a table", 1)[1].split(" A [[source:ID]]", 1)[0]
_RULE21 = "\n21. " + prompt.SYSTEM_PROMPT.split("\n21. ", 1)[1].split("\n", 1)[0]  # calendars
_RULE22 = "\n22. " + prompt.SYSTEM_PROMPT.split("\n22. ", 1)[1].split("\n", 1)[0]  # outlines
_OUTLINE_BULLET = "- [[outline:ID]]" + prompt.SYSTEM_PROMPT.split("- [[outline:ID]]", 1)[1].split("\n", 1)[0]
_CALENDAR_BULLET = "- [[calendar:ID]]" + prompt.SYSTEM_PROMPT.split("- [[calendar:ID]]", 1)[1].split("\n", 1)[0]
_MORE_BULLET = "- [[more:LABEL]]" + prompt.SYSTEM_PROMPT.split("- [[more:LABEL]]", 1)[1].split("\n", 1)[0]
# the more button (DECISIONS 9.43): the recording has none of it
_MORE_NOW = (("it is never written as a paragraph. Never join", "it is never written as a paragraph (except in a [[more:...]] answer, which does not list it). Never join"),
             ("never a few rows after the word including.", "never a few rows after the word including, except in a [[more:...]] answer."),
             ("Two markers the interface fills in from the stored facts.", "Five markers the interface draws: the first two from the stored facts, the third from a stored calendar, the fourth from a stored outline, the fifth as a button."),
             ("do not also list the dates.\n", "do not also list the dates.\n" + _CALENDAR_BULLET + "\n" + _OUTLINE_BULLET + "\n" + _MORE_BULLET + "\n"))
# rules about the response (DECISIONS 9.52): rule 2a, rule 6's lead, rule 8 about cards, rule 15's pointer; read from the prompt as it is now
_RULE2A = "\n2a. " + prompt.SYSTEM_PROMPT.split("\n2a. ", 1)[1].split("\n", 1)[0]
_RESPONSE_RULES_NOW = (
    ("still state the old value.\n3. ", "still state the old value." + _RULE2A + "\n3. "),
    ("6. Every change is logged", "6. Say only what you did: never promise an action with no tool call. Every change is logged"),
    ("After a change, a summary that depends on it is marked out of date and rebuilt automatically; you do not need to rebuild it. "
     "Call generate_summary only when the customer asks for a summary to be written, or for a section that has no rows yet.",
     "Cards are rewritten on their own when what they rest on changes: you do not need to rewrite them. "
     "Call generate_summary only when the customer asks for it."),
    ("This is not the section summaries of rule 8.", "This is not the section cards of rule 8."),
)
_CHART_NOW = _MORE_NOW + _RESPONSE_RULES_NOW + (("\n\nFact categories:", _RULE17 + _RULE18 + _RULE19 + _RULE20 + _RULE21 + _RULE22 + "\n\nFact categories:"),
              ("facts_not_in_summary, summarise, get_matrix)", "facts_not_in_summary, summarise, get_matrix, chart, calendar, get_outline, table)"),
              ("(rules 1-15,", "(rules 1-22,"),
              # the answer form sends a table the customer asks for to the table tool (DECISIONS 9.39)
              (" A [[source:ID]] or [[timeline:ID,ID]] marker goes on a line of its own.", _TABLE_FORM_ADDED + " A [[source:ID]] or [[timeline:ID,ID]] marker goes on a line of its own."),
              # rule 3 since Caldera (DECISIONS 7.32): raise a conflict the customer shows, and never invent why one was missed
              ("say which facts you updated.\n4. ", "say which facts you updated." + _RULE3_ADDED + "\n4. "),
              # a plan answered from its lookups (DECISIONS 9.26)
              ("you do not need to find the answer yet.\n", "you do not need to find the answer yet." + _ANSWER_ONLY_ADDED + "\n"),
              # compose keeps each rule's consequence with it (DECISIONS 9.28)
              ("silent on; and which sources disagree. Leave out",
               "silent on; which sources disagree" + _COMPOSE_ADDED + " Leave out"),
              # search matches meaning too (DECISIONS 9.24)
              ("Search the labelled text of the whole document.", "Search the labelled text of the whole document." + _SEARCH_ADDED),
              # search says where a list item or table row sits, brings its list, and reads a section by the contents page (DECISIONS 9.41)
              (" Naming a section returns that whole section in document order, whatever the query (limit then defaults to 50).", _SEARCH_MAP),
              # get_fact brings the other facts of each fact's section (DECISIONS 9.30)
              ("and how (linked), and any open conflict (conflicts).",
               "and how (linked), and any open conflict (conflicts)." + _GET_FACT_ADDED))


# The plan prompts after ask_customer may be called while exploring (DECISIONS 9.40, 2026-12-05): the explore prompt names it, and
# the changes rule sends a doubt between several values to the card instead of `assumed`.
_ASK_WHILE_PLANNING = (
    ("with answer_only true.",
     "with answer_only true. The one other tool that works is ask_customer: when the customer's words could mean several values or "
     "facts and nothing settles which, call it alone with every one they could mean; it ends the turn with a card of choices and no "
     "plan is written."),
    ("when more than one would fit their words. Leave assumed empty",
     "when more than one would fit their words. If the doubt is which of several keyed values the customer means, do not put it in "
     "assumed: the plan is refused (or not shown) and the customer is asked to choose between those values instead, with "
     "ask_customer where you can call tools. Leave assumed empty"),
)


def _with_chart(obj):
    """Every recorded tool list with `chart` and `table` after the matrix tools, and the texts as `_CHART_NOW` has them
    (DECISIONS 9.37, and 9.39 for the table tool and rule 19, docs/archive/widget-table-plan.md), then `ask_customer` (DECISIONS 9.40).
    The outline tools come after `calendar`, `edit_outline` (the outline changed in the customer's words, 2026-12-07) after
    `answer_outline`; their texts and rule 22 are read from the prompts as they are now."""
    if isinstance(obj, dict):
        return {k: _with_chart(v) for k, v in obj.items()}
    if isinstance(obj, str):
        for old, new in _CHART_NOW:
            obj = obj.replace(old, new)
        for old, new in _ASK_WHILE_PLANNING:  # this function may reach a text twice: the new text must not be added again
            obj = obj if new in obj else obj.replace(old, new)
        return obj
    if not isinstance(obj, list):
        return obj
    out = [_with_chart(v) for v in obj]
    names = [v.get("function", {}).get("name") if isinstance(v, dict) else v for v in out]
    out = [tools.spec_of(tools.PROPOSE_TOOL)
           if isinstance(v, dict) and v.get("function", {}).get("name") == "propose_plan" and "parameters" in v["function"] else v
           for v in out]  # the tool's definition takes answer_only (DECISIONS 9.26); its calls are as recorded
    if "exclude_matrix_rows" in names and "chart" not in names:
        at = names.index("exclude_matrix_rows") + 1
        out[at:at] = [tools.spec_of(tools.BY_NAME[n]) if isinstance(out[0], dict) else n for n in ("chart", "calendar", "outline", "get_outline", "answer_outline",
                                                                                                 "edit_outline", "table", "ask_customer")]
    return out

# RELATE since the recording: the earlier documents' rules are shown to every unit, and DISAGREES covers a unit that
# would do what a rule forbids (and not the same value written another way), and a spoken unit names its speaker.
_RELATE_NOW = (
    ("the unit gives another value or rule for the same thing as the target, without saying that anything changes",
     relate._KIND_LINES["DISAGREES"]),
    ("units of the earlier documents that it may be about.",
     "units of the earlier documents that it may be about. Lines under RULES, when there are any, are the gates and rules "
     "of conduct of the earlier documents: they are candidates for every unit."),
    ("- Choose targets only among the candidates shown under that unit, written exactly as shown, for example d1:p2.31. "
     "Several targets are separated by commas.",
     "- Choose targets only among the candidates shown under that unit and the RULES, written exactly as shown, for "
     "example d1:p2.31. Several targets are separated by commas.\n- Check every unit against the RULES: a unit that says "
     "something will be done that a rule forbids DISAGREES with that rule."),
    # a rule breach is a second BREAKS line under the unit's answer (DECISIONS 7.31)
    ("- Check every unit against the RULES: a unit that says something will be done that a rule forbids DISAGREES with "
     "that rule.", relate.SYSTEM.split("\n- Check every unit against every RULE", 1)[1].split("\n", 1)[0].join(
         ("- Check every unit against every RULE", ""))),
    (", or says that something will be or was done that the target forbids, without saying", ", without saying"),
    ("Answer one line per unit, in the order given:\nID|KIND|target IDs separated by commas, or empty\nID is written "
     "exactly as shown, for example d2:p1.4. After the last line write: END|number of lines",
     "Answer one line per unit, in the order given, and right under it the unit's BREAKS line when it has one:\n"
     "ID|KIND|target IDs separated by commas, or empty\nID|BREAKS|rule IDs separated by commas\nID is written exactly "
     "as shown, for example d2:p1.4. After the last line write: END|number of units"),
    # a spoken unit is led by who said it and their side (DECISIONS 7.33)
    ("Every unit is written [document:unit ID] text. A candidate",
     "Every unit is written [document:unit ID] text. " + relate.SYSTEM.split("[document:unit ID] text. ", 1)[1].split(
         " A candidate", 1)[0] + " A candidate"),
    ("Line format: ID|KIND|target IDs\nAfter the last line write: END|",
     "Line format: ID|KIND|target IDs, and ID|BREAKS|rule IDs under a unit that breaks a rule\nAfter the last line write: END|"),
)


def _with_rules(obj):
    """Every recorded RELATE system prompt as it is asked now (see `_RELATE_NOW`)."""
    if isinstance(obj, dict):
        return {k: _with_rules(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_with_rules(v) for v in obj]
    if isinstance(obj, str):
        for old, new in _RELATE_NOW:
            obj = obj.replace(old, new)
    return obj


def as_prompted_now(stored: dict) -> dict:
    """The stored `prompts` fixture without the per-document GROUP and BRIEF requests, with LABEL asking for names (and with
    the key rules and the flag `example` of 2026-12-07) and RELATE showing the rules, and the matrix tools in the plan prompts
    and the judge's setting."""
    return with_cache_keys(_with_matrix(_with_rules(json.loads(with_check_sides(with_example_flag(with_key_words(with_role_words(with_statement_ids(with_names(
        json.dumps({k: v for k, v in stored.items() if k not in ("GROUP", "BRIEF")})))))))))))


def test_fixtures_exist_and_are_small():
    total = sum(p.stat().st_size for p in load.GOLDEN.rglob("*") if p.is_file())
    assert total < 5_000_000, f"golden fixtures are {total} bytes, over the 5 MB budget"
    for kind in KINDS:
        load.path(kind)


# The intended differences of x-3 (DECISIONS 1.14): a picture is a unit, and a unit has a `ref` (empty but for a Word
# picture). Taking the picture units out of what the readers give now must give back the stored tagging, so no other
# unit, ID or line moved; the pictures themselves are pinned below.
_PICTURE_LINE = re.compile(r"^\[p\d+\.f\d+\] .*\n", re.M)
PICTURES = {  # a scope diagram (Durham p4) and three seals or logos, each on one page only
    ULSTER_PDF: ["p1.f1", "p16.f1"],
    ORACLE_PDF: ["p1.f1", "p4.f1"],
}


def without_pictures(tagging: dict) -> dict:
    return {name: {**doc, "tag": _PICTURE_LINE.sub("", doc["tag"]),
                   "anchors": [a for a in doc["anchors"] if a["kind"] != "picture"]} for name, doc in tagging.items()}


def with_refs(stored: dict) -> dict:
    return {name: {**doc, "anchors": [{**a, "ref": ""} for a in doc["anchors"]]} for name, doc in stored.items()}


def test_tagging_matches():
    produced = produce_tagging()
    assert without_pictures(produced) == with_refs(load.read("tagging")), "the code no longer reproduces golden fixture 'tagging'"
    pictures = {name: [a["id"] for a in doc["anchors"] if a["kind"] == "picture"] for name, doc in produced.items()}
    assert {name: ids for name, ids in pictures.items() if ids} == PICTURES


def test_prompts_match():
    assert produce_prompts() == as_prompted_now(load.read("prompts"))


def test_ids_match():
    check("ids", produce_ids())


# A document is named by its short label (25f8f7c:docs/rewrite/mocks/README.md, "Short document labels") where a
# conflict's title, description or option names it. Durham's labels come from the file name and the kind of document.
DOC_LABELS = {"durham-call-2024-07-24": "Call 24 Jul", "durham-deal-notes": "Deal notes",
          "RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1": "RFP"}


def _named_by_label(text: str) -> str:
    for doc_id, name in DOC_LABELS.items():
        text = text.replace(doc_id, name)
    return text


def with_labels(conflicts: list[dict]) -> None:
    """Rename the documents in each conflict's title, description and option labels (in place)."""
    for c in conflicts:
        c["title"], c["description"] = _named_by_label(c["title"]), _named_by_label(c["description"])
        for o in c["options"]:
            o["label"] = _named_by_label(o["label"])


def with_whole_texts(stored: object, now: object) -> object:
    """A conflict's title, description and option texts were cut with "…" when the stored fixture was recorded and are whole now (7.40): a
    stored string with a cut in it becomes `now`'s when every part around the cuts matches. Anything else is left for the comparison to show."""
    if isinstance(stored, str) and "…" in stored and isinstance(now, str):
        pattern = ".*".join(re.escape(part) for part in stored.split("…"))
        return now if re.fullmatch(pattern, now, re.S) else stored
    if isinstance(stored, dict) and isinstance(now, dict):
        return {k: with_whole_texts(v, now.get(k)) for k, v in stored.items()}
    if isinstance(stored, list) and isinstance(now, list) and len(stored) == len(now):
        return [with_whole_texts(a, b) for a, b in zip(stored, now, strict=True)]
    return stored


def as_built_now(stored: dict) -> dict:
    """The stored `bid_build` fixture with the allowed differences applied
    (25f8f7c:docs/rewrite/steps/04-bid-ledger.md):
    - a fact's `source_call` is now `origin`;
    - every conflict names its `origin` (all ten of Durham's come from the ladder);
    - the report names each document's stored result (`result`) in place of its old run folder (`run`);
    - the report no longer carries the first document's `summaries`: the summary service writes them (phase 4);
    - the build derives the conflict of a value two buyer sources state differently (origin `key`): Durham has one,
      the users of the meter-to-cash module (40 in the document, 60 full users on the call). Intended, phase 5;
    - a conflict names a document by its label, not its ID (phase 6b)."""
    out = json.loads(json.dumps(stored))
    for f in out["facts"]:
        f["origin"] = f.pop("source_call")
    for c in out["conflicts"]:
        c["origin"] = "ladder"
    for d in out["report"]["documents"]:
        d["result"] = d.pop("run").split("/")[1]
    del out["report"]["summaries"]
    with_labels(out["conflicts"])
    out["conflicts"].append(KEY_CONFLICT)
    return out


KEY_CONFLICT = {
    "id": "d:921731b7e4", "origin": "key", "kind": "document", "status": "open", "resolution": None,
    "title": "Two values for meter to cash module users: 40 or 60 full users",
    "description": "The buyer said something different on a call than its document says. The document's value stands until a "
                   "person decides. The buyer's sources give 40 and 60 full users for the meter to cash module users.",
    "fact_ids": ["f_00301ff043", "f_1cc6ab4292", "f_f89f4caf17", "f_b5d1056dab"],
    "options": [
        {"label": "The value is 40", "text": "The document's value stands: 40", "citation": None,
         "changes": [{"op": "set_value", "key": "meter-to-cash-module.users", "value": "40", "kind": "decision"}]},
        {"label": "The value is 60 full users", "text": "The other statement holds: 60 full users", "citation": None,
         "changes": [{"op": "set_value", "key": "meter-to-cash-module.users", "value": "60 full users", "kind": "decision"}]},
        {"label": "Ask the buyer", "text": "", "citation": None, "changes": [], "question": True},
    ],
    "reason": "key meter-to-cash-module.users", "doc_id": "", "closed_by": "",
}


def as_replayed_now(stored: dict) -> dict:
    """The stored `replay` fixture with each conflict's `origin`: a contradiction of the document is a `check`, a conflict
    between documents `ladder`, one the chat raised `raised`; and the open `key` conflict the build now derives
    (KEY_CONFLICT), after the other open ones."""
    out = json.loads(json.dumps(stored))
    out.pop("live")  # the stored fixture has it: State.live was removed, nothing read it
    for c in out["conflicts"]:
        c["origin"] = {"source": "check", "document": "ladder", "raised": "raised"}[c["kind"]]
    with_labels(out["conflicts"])
    with_ask_the_buyer(out)
    shown = {**KEY_CONFLICT, "note": "", "acknowledged": ""}
    at = sum(c["status"] == "open" for c in out["conflicts"])
    out["conflicts"].insert(at, shown)
    with_feed_words(out)
    with_choice_tags(out)
    with_several_in_one_document(out)
    with_value_history(out)
    return out


ASK_THE_BUYER = {"label": "Ask the buyer", "text": "", "citation": None, "changes": [], "question": True}


def with_ask_the_buyer(out: dict) -> None:
    """Every conflict offers "Ask the buyer" as its last option (DECISIONS 9.54): the contradictions of a document and the
    conflicts the chat raised, in the view and in the `raise` entries that hold them."""
    for c in out["conflicts"]:
        if c["kind"] in ("source", "raised"):
            c["options"].append(dict(ASK_THE_BUYER))
    for row in [*out["ledger"], *out["changes"]]:
        if row["op"] == "raise":
            row["fields"]["options"].append(dict(ASK_THE_BUYER))


def with_choice_tags(out: dict) -> None:
    """An answer's changes name their resolve entry (`choice`), and a choice in the feed lists each pick (`picks`). The
    recording's choices were each one option, and each change followed its resolve."""
    latest: dict[str, str] = {}
    for e in out["ledger"]:
        if e["op"] == "resolve":
            latest[e["conflict_id"]] = e["id"]
        elif e["conflict_id"] and e["op"] in ("edit", "delete", "set_value", "retire"):
            e["choice"] = latest[e["conflict_id"]]
    for row in out["changes"]:
        if row["op"] == "resolve":
            row["picks"] = [{"label": row["choice"], "effects": row["effects"]}] if row["effects"] else []


def with_value_history(out: dict) -> None:
    """A value's history says who set each earlier value, when and why, and which document retired a team value (DECISIONS
    7.5, 2026-12-07); a value says which open team conflict it is under review in (`review`). The recording's values came
    from the documents and none was retired or under review."""
    for v in out["values"]:
        v["review"] = None
        v["earlier"] = [{**e, "entry_id": None, "source": "", "reason": "", "retired_by": ""} for e in v["earlier"]]  # no `at`: times are taken out


def with_several_in_one_document(out: dict) -> None:
    """A key one buyer document gives several values (DECISIONS 8.11, 2026-12-07): the buyer's document gives the
    presentations two values ("TBD" and an estimate), so they are listed as several in one document and are no
    placeholders; the deal notes' TBD still is one, and the call's dated week still stands."""
    v = next(v for v in out["values"] if v["key"] == "presentations.date")
    estimate, tbd = v["other"]
    assert tbd["fact_ids"] == ["f_18c28476e2", "f_0bb953965b"]  # the buyer document's TBD, then the deal notes'
    v["other"] = [{**tbd, "fact_ids": ["f_0bb953965b"]}, {**estimate, "why": "several in one document"},
                  {**tbd, "fact_ids": ["f_18c28476e2"], "why": "several in one document"}]
    v["reason"] = "A stated date replaces the estimate or placeholder (TBD)."


def with_feed_words(out: dict) -> None:
    """The changes feed as it reads now: a change on a fact names the fact's first page; an undone change who undid it (the
    newest undo that targets it; when is a wall-clock field, scrubbed); a set value names the value and the value it
    replaced; a choice lists what it changed, and the changes it made are not rows of their own."""
    facts = {f["fact_id"]: f for f in out["facts"]}
    undos = {e["target"]: e for e in out["ledger"] if e["op"] == "undo"}
    made = {e["id"] for e in out["ledger"] if e["op"] in ("edit", "delete", "set_value") and e.get("conflict_id")}
    out["changes"] = [c for c in out["changes"] if c["id"] not in made]
    for c in out["changes"]:
        f = facts.get(c["fact_id"]) if c["fact_id"] else None
        if f is not None:
            cite = (f["citations"] or [{}])[0]
            c["fact_page"] = cite.get("page_label") or (str(cite["page"]) if "page" in cite else "")
        if c["undone"]:
            c["undone_source"] = undos[c["id"]]["source"]
        if c["op"] == "set_value":
            c["before"] = {"value": "62 users"}
            c["description"] = "Set Acquire to dispose: Users from 62 users to a custom value"
            c["value_name"] = "Acquire to dispose: Users"
        if c["op"] == "resolve":  # option 0 deleted one fact (the entry logged right after the choice); option 1 changed none
            ids = [e["id"] for e in out["ledger"]]
            if c["fields"]["option"] == 0:
                gone = facts[out["ledger"][ids.index(c["id"]) + 1]["fact_id"]]
                c["effects"] = [f"Deleted \u201c{gone['text']}\u201d"]
            else:
                c["effects"] = ["Closes the conflict. Both facts stay as they are."]


def as_chatted_now(stored: dict) -> dict:
    """The stored `chat_turn` fixture where the state message counts the open conflicts: one more, the `key` conflict, and
    a conflict's title names a document by its label."""
    text = json.dumps(stored)
    assert text.count("waiting for the customer: 17. Keyed") == text.count("waiting for the customer: 17.")
    text = text.replace("waiting for the customer: 17. Keyed", "waiting for the customer: 18. Keyed")
    # a plan step may name a conflict by its own ID (DECISIONS 9.16)
    text = text.replace("only IDs a tool returned; when a step covers more",
                        "only IDs a tool returned (a conflict by its own ID as the tools gave it, like [d:0123456789] or "
                        "[q:f_0123456789]; never rewrite it as a fact ID); when a step covers more")
    # a command is planned as said (docs/chat-fix-plan.md 8.3)
    text = text.replace("is a step that raises a conflict. The last step",
                        "is a step that raises a conflict. When the customer's words say what to change and where, plan exactly that "
                        "and leave assumed empty; never read an instruction as a request for an explanation. The last step")
    # the outline-edit reply and the open-conflict sentence (docs/chat-fix-plan.md 9.2)
    text = text.replace("and the questions it could not settle.",
                        "and the questions it could not settle. After edit_outline or answer_outline, put the marker on a line of its "
                        "own and say in one or two sentences what changed; do not repeat the counts, the packaging block or the open "
                        "questions unless this change altered them.")
    text = text.replace("The shape of a table answer (",
                        "Mention an open conflict only when it bears on what the customer asked, or this turn raised or settled it.\\n"
                        "The shape of a table answer (")
    # the stored plan no longer has a mode, and a search with no embedder says it was by words only
    text = text.replace('"mode": "heavy", ', "")
    text = text.replace("for new information that is one value.",
                        "for new information that is one value. Never record a limit, cap, threshold, allowance or approval level the "
                        "customer calls ours (\\\"our limit\\\", \\\"we allow\\\") as a value or a fact: those are company rules, changed only "
                        "on the Company rules page; say so and change nothing.")  # company rules, 2026-12-16
    note = 'This run has no labelled text, so only facts were searched.\\"}'
    assert note in text
    text = text.replace(note, note[:-3] + ' Searched by words only: the search by meaning is not available.\\"}')
    return with_argument_descriptions(with_about(json.loads(_named_by_label(text))))


# Argument descriptions the tool specs gained after the recording (DECISIONS 9.38): tool name -> argument -> description.
DESCRIBED_LATER = {
    "set_value": {"new": "true only to add a key no value has yet"},
    "raise_conflict": {
        "title": "what the facts disagree about, in a few words", "description": "how they disagree",
        "fact_ids": "the facts that disagree",
        "options": "at least two: each a choice the customer can make, with the changes it makes if chosen"},
    "search": {"limit": "hits per query: default 10, at most 50 for one query; with queries, at most 6 per query"},
    "resolve_conflict": {"option": "the chosen option's index, counting from 0, as list_conflicts shows it"},
}


def with_argument_descriptions(data):
    """The stored tool specs with the descriptions of `DESCRIBED_LATER` added."""
    if isinstance(data, dict):
        for name, described in DESCRIBED_LATER.items():
            if isinstance(data.get("function"), dict) and data["function"].get("name") == name and "parameters" in data["function"]:
                props = data["function"]["parameters"]["properties"]
                for arg, said in described.items():
                    props[arg]["description"] = said
        for value in data.values():
            with_argument_descriptions(value)
    elif isinstance(data, list):
        for value in data:
            with_argument_descriptions(value)
    return data


def test_bid_build_matches():
    now = produce_bid_build()
    assert now == {**(old := as_built_now(load.read("bid_build"))), "conflicts": with_whole_texts(old["conflicts"], now["conflicts"])}


def test_replay_matches():
    now = produce_replay()
    assert now == {**(old := as_replayed_now(load.read("replay"))), "conflicts": with_whole_texts(old["conflicts"], now["conflicts"])}


def test_scripted_extraction_matches():
    now = produce_extract()
    assert now == as_extracted_now(load.read("extract"), now)


# A call fact's source names each speaker since DECISIONS 7.33 ("Marco Delgado (buyer) and Sam Whitfield (our side)
# speaking"); the recording has the sides alone. The names are pinned in tests/chat/test_chat_points.py.
_NAMED_SIDE = re.compile(r"[A-Z][\w.'-]*(?: [A-Z][\w.'-]*)* \((buyer|the buyer's adviser|our side|another party)\)")


def without_speaker_names(turn: dict) -> dict:
    return json.loads(_NAMED_SIDE.sub(r"\1", json.dumps(turn)))


def without_document_map(turn: dict) -> None:
    """Since the document map (DECISIONS 9.41) a bid with read documents sends its contents page as the second message of
    every model call, and a search hit at a list item or table row says where it sits; the recording has neither. Each call
    has the page, and both are taken out here."""
    for call in turn["model_calls"]:
        page = call["messages"].pop(1)
        assert page["role"] == "system" and page["content"].startswith(contents.HEADER)
        for m in call["messages"]:
            if m["role"] == "tool":
                m["content"] = re.sub(r', "where": "[^"]*"|"where": "[^"]*", ', "", m["content"])


# The intended differences of 2026-12-07 in a chat turn: the flag `example` (DECISIONS 3.16) is in the chat's flag list and in
# every flag enum of the tool specs, and a value under review (DECISIONS 7.5) is named in get_values's statuses and at the end
# of rule 13.
_REVIEW_WORDS = (
    ("decided when the bid team set it), what the other",
     "decided when the bid team set it; under_review when a document read after the bid team set the value gives another (settle "
     "it with resolve_conflict on the conflict named under under_review, or by setting that same value again, which keeps the "
     "team's); several when one buyer document gives the key a value per thing it names (no single value: listed, not a "
     "dispute)), what the other"),
    ("An option with no changes leaves every fact exactly as it is.",
     "An option with no changes leaves every fact exactly as it is. Give the choices only: \\\"Ask the buyer\\\" is added to every "
     "conflict as its last option, and giving it yourself is refused."),
    ("Resolve a conflict. Only when the customer has stated the choice in this conversation.",
     "Resolve a conflict. Only when the customer has stated the choice in this conversation. Every conflict has an option "
     "\\\"Ask the buyer\\\", shown by list_conflicts: choosing it changes nothing and leaves the conflict open, marked asked."),
    ("asks for that record to be changed.\\n14.",
     "asks for that record to be changed. A value under review is settled by resolve_conflict on its conflict.\\n14."),
)


def with_example_and_review(turn: dict) -> dict:
    """A chat turn as `as_chatted_now` gives it, with the flag `example` and the words about a value under review."""
    text = json.dumps(turn)
    text = text.replace('"precedence", "both-sides"]', '"precedence", "both-sides", "example"]')
    text = text.replace("tentative, precedence, both-sides.\\n\\nHOW TO WRITE", "tentative, precedence, both-sides, example.\\n\\nHOW TO WRITE")
    for old, new in _REVIEW_WORDS:
        assert old in text
        text = text.replace(old, new)
    return json.loads(text)


GONE_TOOLS = ("get_summary", "facts_not_in_summary", "generate_summary")  # removed by F8 WP5a: the cards write themselves
OVERVIEW_TOOLS = ("get_overview", "change_overview", "get_bid", "plan_outline", "get_company_rules", "use_skill", "check_company_rules")  # use_skill and check_company_rules: the skills pilot (2026-12-16); get_bid (DECISIONS 9.53): the bid's own record; plan_outline (9.58): code-only planning fields; get_company_rules last (company rules, step 4)
_RULE23 = "\n23. " + prompt.SYSTEM_PROMPT.split("\n23. ", 1)[1].split("\n", 1)[0]  # the bid itself
_RULE24 = "\n24. " + prompt.system_prompt().split("\n24. ", 1)[1].split("\n\nFact categories:", 1)[0]  # skills, with the list of them
# rule 8 and rule 15 after F8 (owner's answer 24), and the lookups the explore prompt names, without the removed tools
_AFTER_F8 = (
    ("Cards are rewritten on their own when what they rest on changes: you do not need to rewrite them. Call generate_summary only when the customer asks for it.",
     "The Overview's cards are rewritten on their own when what they rest on changes: do not rewrite them."),
    ("8. Each section (buyer, submission, gates, scoring, questions, contract, requirements) has one summary in fixed rows, each row citing the facts it rests on. The Overview's", "8. The Overview's"),
    ("This is not the section cards of rule 8.", "This is not one of the Overview's cards (rule 8)."),
    ("list_conflicts, get_summary, facts_not_in_summary, summarise", "list_conflicts, summarise"),
)


def _with_overview(obj):
    """Every recorded tool list with the Overview's two tools after `ask_customer` (the last of the others), and `get_overview`
    among the tools that read, which the explore prompt names (2026-12-08); then `get_bid` and rule 23 (DECISIONS 9.53)."""
    if isinstance(obj, dict):
        return {k: _with_overview(v) for k, v in obj.items()}
    if isinstance(obj, str):
        text = obj.replace("calendar, get_outline, table); a tool that changes", "calendar, get_outline, table, get_overview, get_bid, get_company_rules, use_skill); a tool that changes").replace(
            "\n\nFact categories:", _RULE23 + _RULE24 + "\n\nFact categories:")
        for old, new in _AFTER_F8:
            text = text.replace(old, new)
        # the changes a plan lists gained the check of the company rules (rules_check)
        return text.replace("(op matrix, with the row ID), and nothing", "(op matrix, with the row ID), a check of the company rules with check_company_rules (op rules_check, id company-rules), and nothing")
    if not isinstance(obj, list):
        return obj
    out = [_with_overview(v) for v in obj if (v.get("function", {}).get("name") if isinstance(v, dict) else v) not in GONE_TOOLS]
    # list_conflicts gained `origin` (company rules, step 4): its recorded spec is the one of today
    out = [tools.spec_of(tools.BY_NAME["list_conflicts"]) if isinstance(v, dict) and v.get("function", {}).get("name") == "list_conflicts" else v for v in out]
    # resolve_conflict's description says that a company-rule conflict is answered by a click (the skills pilot, 2026-12-16)
    out = [{**v, "function": {**v["function"], "description": tools.BY_NAME["resolve_conflict"].description}}
           if isinstance(v, dict) and v.get("function", {}).get("name") == "resolve_conflict" else v for v in out]
    names = [v.get("function", {}).get("name") if isinstance(v, dict) else v for v in out]
    if "ask_customer" in names and "get_overview" not in names:
        at = names.index("ask_customer") + 1
        out[at:at] = [tools.spec_of(tools.BY_NAME[n]) if isinstance(out[0], dict) else n for n in OVERVIEW_TOOLS]
    return out


def without_message_kind(data):
    """The turn as recorded before the planner said what kind of message it was (DECISIONS 9.19, 2026-12-10): no `kind` in the plan
    call's arguments or in the stored plan, no `buyer` mark on a listed change."""
    if isinstance(data, dict):
        if isinstance(data.get("arguments"), str) and '"kind": "do"' in data["arguments"]:
            data["arguments"] = json.dumps({k: v for k, v in json.loads(data["arguments"]).items() if k != "kind"})
        if data.get("kind") == "do":
            data.pop("kind")
        note = " " + COMPOSE_SHAPE_CHANGE  # stage 4: the compose call of a plan of kind do carries a note on the reply's shape
        if data.get("role") == "user" and isinstance(data.get("content"), str) and data["content"].endswith(note):
            data["content"] = data["content"][: -len(note)]
        if "op" in data and "id" in data and data.get("buyer") is True:
            data.pop("buyer")
        for value in data.values():
            without_message_kind(value)
    elif isinstance(data, list):
        for value in data:
            without_message_kind(value)


def without_dismissed(data):
    """The tool specs as recorded before resolve_conflict could close a conflict as not a real one (DECISIONS 7.40, 2026-12-15)."""
    if isinstance(data, dict):
        fn = data.get("function")
        if isinstance(fn, dict) and fn.get("name") == "resolve_conflict" and "parameters" in fn:
            props = fn["parameters"]["properties"]
            props.pop("dismissed", None)
            props["text"]["description"] = "a custom answer instead of an option"
        for value in data.values():
            without_dismissed(value)
    elif isinstance(data, list):
        for value in data:
            without_dismissed(value)


def without_acting_as_note(turn: dict) -> None:
    """The turn as recorded before every message was sent with the note of the role under Acting as (no role, here)."""
    for call in turn["model_calls"]:
        call["messages"] = [m for m in call["messages"] if m != {"role": "system", "content": NO_ROLE}]


def test_scripted_chat_turn_matches():
    now = without_speaker_names(produce_chat_turn())
    without_acting_as_note(now)
    # Since DECISIONS 9.31 the reply carries a report of what the chat changed, built by code; the recording has none.
    for report in (now["reply"].pop("report"), now["events"][-1]["message"].pop("report")):
        assert [(c["op"], c["fact_id"]) for c in report["changed"]] == [("edit", now["input"]["target"])]
        assert report["not_made"] == []
    without_document_map(now)
    without_message_kind(now)
    without_dismissed(now)
    assert now == _with_overview(with_example_and_review(as_chatted_now(load.read("chat_turn"))))
