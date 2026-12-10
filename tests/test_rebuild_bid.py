"""scripts/rebuild_bid.py on a scripted model: a bid is made from files, its call's speakers confirmed, and every document read."""

import asyncio
import importlib.util
import sys
from pathlib import Path

from apikit import ScriptedModels
from conftest import ScriptedClient, task_name, who_answer

from fact_extractor.llm import Scripted
from fact_extractor.summaries import arrangement

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "rebuild_bid.py"


def load():
    spec = importlib.util.spec_from_file_location("rebuild_bid", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rebuild_bid"] = mod
    spec.loader.exec_module(mod)
    return mod


def write_files(tmp_path):
    (tmp_path / "rfp.md").write_text("# RFP\n\nProposals are due June 10, 2026.\n")
    (tmp_path / "call.txt").write_text(
        "Meeting: Kickoff\nDate: 2026-08-12\n[00:00:04] Dana Pike: The budget is fixed at 90,000 dollars.\n"
        "[00:00:20] Tom Okafor: We plan a discount on the budget.\n")
    (tmp_path / "notes.md").write_text("# Deal notes\n\nExported 2026-08-14.\n\nChase the reference.\n")


def spec_named(rb, bid_id):
    return rb.BidSpec(bid_id, bid_id.title(), (rb.Doc("rfp.md", "rfp", "2026-05-01"), rb.Doc("call.txt", "call-transcript", "2026-08-12"),
                                               rb.Doc("notes.md", "deal-notes", "2026-08-14")))


def model(req):
    kind = task_name(req)
    if kind == "WHO":
        return who_answer(req)
    if kind not in ("LABEL", "STATE"):
        return "END|0\n"
    ids = [i.strip() for i in req.task.splitlines()[2].split(",")]
    lines = {ln[1:].partition("] ")[0]: ln.partition("] ")[2] for ln in req.document.splitlines() if ln.startswith("[")}
    out = [f"{i}|{'R' if 'due' in lines[i] or 'budget' in lines[i] else '-'}" for i in ids]
    return "\n".join(out) + f"\nEND|{len(ids)}\n"


async def test_a_bid_is_rebuilt_from_its_files(tmp_path):
    rb = load()
    write_files(tmp_path)
    models = ScriptedModels(reader_client=ScriptedClient(model))
    bid, n = await rb.rebuild(spec_named(rb, "test"), tmp_path / "runs", models, Scripted(probability=0.05), model="m", base=tmp_path)
    m = bid.manifest()
    assert n > 0 and all(d.status == "extracted" and d.result for d in m.documents)
    assert m.documents[1].speakers_confirmed and bid.paths.facts.is_file() and bid.paths.pairs.is_file()
    assert arrangement.read(bid) is not None  # the Overview is laid out after the first read, as the app does


def test_two_bids_in_one_run_share_one_event_loop(tmp_path, monkeypatch):
    """One client is used for every bid, so every call must come from the same loop (the live run failed on the second bid)."""
    rb = load()
    write_files(tmp_path)
    loops: set[int] = set()

    def spying(req):
        loops.add(id(asyncio.get_running_loop()))
        return model(req)

    printed: list[str] = []
    specs = [spec_named(rb, "first"), spec_named(rb, "second")]
    runs = tmp_path / "runs"
    original = rb.rebuild

    async def rebuild_here(spec, root, models, decisions, **kw):
        return await original(spec, root, models, decisions, base=tmp_path, **kw)

    monkeypatch.setattr(rb, "rebuild", rebuild_here)
    asyncio.run(rb.rebuild_all(specs, runs, ScriptedModels(reader_client=ScriptedClient(spying)), Scripted(probability=0.05), model="m",
                                out=printed.append))
    assert len(printed) == 2 and printed[0].startswith("first: ") and printed[1].startswith("second: ")
    assert len(loops) == 1
