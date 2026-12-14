"""The CHECK call on a stored reading, to compare the model's contradictions (their sides, and the units behind each) with the
reading's own. The prompt is the pipeline's (`extract.pipeline.ask_check`): the reading's tagged document, its playbook's system
prompt and the CHECK task, with the pipeline's settings. `listing` builds the prompt and shows the old answer with no model call.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..domain.records import Rec, rec_list, recs, strs, text
from ..domain.types import UnitId
from ..domain.units import Tagged
from ..extract.check import CheckLine
from ..extract.config import Config
from ..extract.pipeline import Job, ask_check, check_spec, executor
from ..llm import LLMClient, Scripted
from ..playbooks import Playbook
from ..playbooks import load as load_playbook
from ..store import ResultPaths, load_tagged
from ..store.fs import read_json_or

__all__ = ["Reading", "ReadingError", "listing", "load", "report", "run"]


class ReadingError(Exception):
    """The folder is not a stored reading this can use."""


@dataclass(frozen=True)
class Reading:
    folder: Path
    doc: Tagged
    playbook: Playbook
    deal_id: str
    old: tuple[Rec, ...]  # the reading's Q facts, as stored


def load(folder: Path) -> Reading:
    """A stored reading's units, playbook and Q facts."""
    paths = ResultPaths(folder)
    meta = read_json_or(paths.meta, {})
    if not isinstance(meta, dict) or not paths.units.exists():
        raise ReadingError(f"{folder} has no meta.json and units.json: give a reading folder such as runs/_docs/<doc>/res_*")
    doc = load_tagged(paths, text(meta, "doc_id"))
    if doc is None:
        raise ReadingError(f"{paths.units} holds no units")
    pb = load_playbook(text(meta, "playbook").split("@")[0])
    facts = read_json_or(paths.facts, [])
    return Reading(folder, doc, pb, text(meta, "deal_id"), tuple(f for f in rec_list(facts) if text(f, "category") == "Q"))


def _job(reading: Reading, model: str) -> Job:
    return Job(reading.deal_id, Config(), model=model)


def _old(facts: tuple[Rec, ...]) -> list[str]:
    out = [f"The reading's own Q facts ({len(facts)}):"]
    for f in facts:
        units = ", ".join(text(c, "id") for c in recs(f, "citations"))
        out.append(f"  - {text(f, 'text')}  [{text(f, 'origin')}, {text(f, 'status')}] units {units}")
        out += [f"      side: {text(s, 'text')}  ({', '.join(strs(s, 'ids'))})" for s in recs(f, "sides")]
    return out


def listing(reading: Reading, *, model: str = "") -> str:
    """The prompt's size and the old Q facts; no model call."""
    request = executor(reading.doc, reading.playbook, Scripted(), job=_job(reading, model)).request(check_spec(Config()))
    chars = len(request.system) + len(request.document) + len(request.task)
    head = [f"{reading.folder}: {reading.doc.doc_id}, playbook {reading.playbook.key}, {len(reading.doc.anchors)} units",
            f"CHECK prompt: system {len(request.system)} + document {len(request.document)} + task {len(request.task)} characters "
            f"(about {chars // 4} tokens); effort {request.effort}, at most {request.max_output_tokens} output tokens"]
    return "\n".join([*head, *_old(reading.old)])


def report(reading: Reading, lines: list[CheckLine]) -> str:
    """Each line the model gave: what disagrees, each side with its units and their words, and the problems."""
    out = [f"The CHECK answer ({len(lines)} lines):"]
    for n, ln in enumerate(lines, start=1):
        out.append(f"{n}. {ln.text}")
        groups = [(f"side {i}: {s.text}", s.ids) for i, s in enumerate(ln.sides, start=1)] or [("no sides (older shape)", ln.ids)]
        for title, ids in groups:
            out.append(f"   {title}")
            for uid in ids:
                u = reading.doc.anchors.get(UnitId(uid))
                where = f"page {u.page_label or u.page}" if u is not None else "?"
                out.append(f"     {uid} ({where}): {u.text if u is not None else ''}")
        out += [f"   problem: {p}" for p in ln.problems]
    return "\n".join(out)


async def run(reading: Reading, client: LLMClient, *, model: str = "") -> str:
    """Ask CHECK once and report the answer beside the reading's own Q facts."""
    result, lines = await ask_check(reading.doc, reading.playbook, client, job=_job(reading, model))
    head = [f"CHECK call: {result.record.status}, {result.record.lines} lines, "
            f"{result.record.usage.output_tokens} output tokens, {result.record.seconds} s"]
    return "\n\n".join(["\n".join(head), report(reading, lines), "\n".join(_old(reading.old))])
