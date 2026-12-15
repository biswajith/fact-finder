"""SUGGEST: the answers a bid team could give to each open conflict, worded by a model from the conflict's full sources.

The input is a list of conflict briefs (`ledger.brief`: id, question, title, description, every source in full, the sides of a
contradiction). The call is shown them in batches of at most `BATCH` and names, for each, 2 to 4 answers with a sentence on what
each rests on. The answer is closed (`K<number>|answer|why`) and checked here: a number that is not in the batch is dropped, an
empty answer is dropped, and a conflict left with fewer than 2 or more than 4 answers gets none (it is asked again at the next read).

The answer is stored (`answers/suggestions.json`): `{"conflicts": {conflict id: {"hash", "suggestions": [{"label", "why"}]}}, "prompt",
"calls", "asked"}`. `hash` is the hash of what the model was shown that can change (title, description, the sources' and sides' words), so a
conflict is asked again only when its words or the prompt wording changed. A failed batch keeps the stored entries of its conflicts and
leaves the stored wording as it was, so the next run asks again. With no client nothing is asked and the stored answer stays.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence

from ..domain.ids import prompt_hash
from ..domain.records import Rec, as_list, recs, rec_list, text
from ..domain.types import Json
from ..extract import CallSpec, Config, Executor
from ..llm import LLMClient
from ..text.clip import flat
from ..text.templates import load

BATCH = 20  # conflicts in one call
SUGGEST_MAX_OUTPUT_TOKENS = 6000
SUGGEST_EFFORT = "medium"
MIN_ANSWERS, MAX_ANSWERS = 2, 4

SUGGEST_SYSTEM = load("fact_extractor.bid", "prompts/suggest-system.md")

_LINE = re.compile(r"^\s*K(\d+)\s*\|([^|\n]*)\|([^|\n]*)$", re.M)


def brief_hash(b: Rec) -> str:
    """The hash of what can change what the model would say: the title, the description, the words of every source and side."""
    parts = [text(b, "title"), text(b, "description"), *(text(s, "text") for s in recs(b, "sources")),
             *(text(s, "text") for s in recs(b, "sides"))]
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def _block(n: int, b: Rec) -> str:
    lines = [f"K{n}", f"question: {flat(text(b, 'question'))}", f"title: {flat(text(b, 'title'))}", f"description: {flat(text(b, 'description'))}"]
    for s in recs(b, "sources"):
        where = ", ".join(x for x in (text(s, "doc_label"), text(s, "section"), f"page {text(s, 'page')}" if text(s, "page") else "") if x)
        said = f" ({flat(text(s, 'said'))})" if text(s, "said") else ""
        lines.append(f"source [{where}]{said}: {flat(text(s, 'text'))}")
    for s in recs(b, "sides"):
        lines.append(f"position: {flat(text(s, 'text'))}")
        lines += [f"  stated in [{', '.join(x for x in (text(p, 'doc_label'), text(p, 'section'), text(p, 'page')) if x)}]: {flat(text(p, 'text'))}"
                  for p in recs(s, "places")]
    return "\n".join(lines)


def suggest_task(briefs: Sequence[Rec]) -> str:
    return "TASK SUGGEST\n\nCONFLICTS:\n" + "\n\n".join(_block(n, b) for n, b in enumerate(briefs, start=1))


def suggest_prompt() -> str:
    """Which wording SUGGEST is asked with: the system prompt and the task for one stand-in conflict."""
    stand_in: Rec = {"id": "c", "question": "Which of these should stand?", "title": "A title", "description": "A description.",
                     "sources": [{"doc_label": "Document", "section": "A section", "page": "1", "text": "A statement.", "said": ""}], "sides": []}
    return prompt_hash(SUGGEST_SYSTEM, suggest_task([stand_in]))


def parse_suggestions(answer: str, count: int) -> dict[int, list[Rec]]:
    """The answers of a SUGGEST answer by conflict number (1-based, within `count`): `{"label", "why"}` each. A number out of range and
    an empty answer are dropped, a repeated answer is kept once, and a conflict left with fewer than 2 or more than 4 answers has none."""
    found: dict[int, list[Rec]] = {}
    for m in _LINE.finditer(answer):
        n, label, why = int(m.group(1)), " ".join(m.group(2).split()), " ".join(m.group(3).split())
        if 1 <= n <= count and label and all(s["label"] != label for s in found.get(n, [])):
            found.setdefault(n, []).append({"label": label, "why": why})
    return {n: s for n, s in found.items() if MIN_ANSWERS <= len(s) <= MAX_ANSWERS}


def entries(stored: Mapping[str, Json] | None) -> dict[str, Rec]:
    """The stored entries by conflict ID, each `{"hash", "suggestions"}`; anything else in the file is ignored."""
    got = (stored or {}).get("conflicts")
    out: dict[str, Rec] = {}
    if isinstance(got, dict):
        for cid, e in got.items():
            if isinstance(e, dict) and isinstance(e.get("hash"), str):
                out[str(cid)] = {"hash": e["hash"], "suggestions": as_list({"label": text(s, "label"), "why": text(s, "why")}
                                                                       for s in rec_list(e.get("suggestions")) if text(s, "label"))}
    return out


def current(stored: Mapping[str, Json] | None, b: Rec) -> list[Rec]:
    """The suggestions stored for the conflict of brief `b`, when they were made for what it says now; none otherwise."""
    e = entries(stored).get(text(b, "id"))
    return rec_list(e["suggestions"]) if e is not None and e["hash"] == brief_hash(b) else []


def _as_json(kept: Mapping[str, Rec]) -> Json:
    out: dict[str, Json] = {k: v for k, v in kept.items()}
    return out


def _store(kept: dict[str, Rec], batch: Sequence[Rec], answer: str) -> None:
    """The entries of one answered batch into `kept`. A conflict with nothing usable loses its entry (the old words' suggestions do not fit)
    and is asked again at the next read."""
    made = parse_suggestions(answer, len(batch))
    for n, b in enumerate(batch, start=1):
        if n in made:
            kept[text(b, "id")] = {"hash": brief_hash(b), "suggestions": as_list(made[n])}
        else:
            kept.pop(text(b, "id"), None)


async def check_suggest(briefs: Sequence[Rec], client: LLMClient | None, *, stored: Mapping[str, Json] | None = None,
                        cfg: Config | None = None) -> Rec:
    """What `suggestions.json` holds. Only the conflicts whose hash, or the prompt wording, changed are asked (in batches of `BATCH`); the
    stored entries of the others stay. Entries of conflicts that are no longer in `briefs` are dropped. No client asks nothing and
    leaves the stored answer; a failed batch keeps its conflicts' stored entries and the stored wording (so the next run asks again)."""
    old: Rec = {**stored} if stored else {}
    if client is None:
        return {**old, "asked": False} if old else {"conflicts": {}, "calls": [], "asked": False}
    prompt, have = suggest_prompt(), entries(old)
    same_prompt = old.get("prompt") == prompt
    kept: dict[str, Rec] = {text(b, "id"): have[text(b, "id")] for b in briefs if text(b, "id") in have}
    todo = [b for b in briefs if not same_prompt or text(b, "id") not in have or have[text(b, "id")]["hash"] != brief_hash(b)]
    if not todo:
        return {**old, "conflicts": _as_json(kept), "asked": False}
    run = Executor(client, cfg or Config(), system="", document="")
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    done = await run.run_round([CallSpec(f"SUGGEST#{n}", "suggest", suggest_task(b), SUGGEST_MAX_OUTPUT_TOKENS, effort=SUGGEST_EFFORT,
                                         system=SUGGEST_SYSTEM) for n, b in enumerate(batches, start=1)])
    for batch, got in zip(batches, done, strict=True):
        if got.record.status != "failed":
            _store(kept, batch, got.text)
    calls: list[Json] = [c.to_json() for c in run.records]
    ok = all(g.record.status != "failed" for g in done)
    return {"conflicts": _as_json(kept), "prompt": prompt if ok else old.get("prompt", ""), "calls": calls, "asked": True}


__all__ = ["SUGGEST_SYSTEM", "brief_hash", "check_suggest", "current", "entries", "parse_suggestions", "suggest_prompt", "suggest_task"]
