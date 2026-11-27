"""Reference ("gold") fact lists from the golden-dataset builder, instead of by hand.

Recall (`score`) is measured against a reference list, one `CODE|fact|IDs|flags` line per
fact. Writing that list by hand is the slow part. `goldset` (src/goldset) builds checked
cases for a prompt over a source: a worker writes the expected output with verbatim-quote
evidence, code and a gate check it, and what fails is corrected or handed to a human. This
module feeds it the tagged RFP and turns what it accepts back into a gold file.

How the pieces fit:
- The source is the tagged text (`read.tag`), one unit per line, `[id] text`, with page markers and blank
  lines placed so goldset's chunker only cuts at page and section boundaries (`source_text`).
- There is one prompt per category. The case input is the ID of one unit; the expected output
  is that unit's gold line(s) in exactly the gold format, or NONE. The wording shares the
  extractor's definitions: the category and the flag tests from `playbooks.definitions`, the same
  constants the rfp playbook's system prompt is built from. The reader and the rule for what a point
  is are read from that playbook's body (`prompt_text`); the writing rules are goldset's own (`_WRITING`).
- `mandatory` and `desirable` are never asked of the model; code sets them from the cited
  unit's own wording (`text.modal_flags`), the same as in the extractor.
- `to_gold` parses and checks every accepted case again, drops what cannot be a gold line,
  and merges one unit filed under two categories into one line with alternates (`C/R`).

The result is a checked sample, not every fact in the RFP: goldset writes a budgeted number
of cases per category and the planner picks which units to cover. `score` measures recall
against whatever the list holds, so that is a valid yardstick, but a high recall on it is not
"found every fact". goldset's coverage figure says how much of the document the cases touch
(for a text source: the share of its page and section chunks), not how many facts were found.

Not in this version: Q (contradictions). A contradiction cites two places, so its case needs
a different shape (two unit IDs in, one line out).

goldset is imported inside the functions, so this module imports without the `evals` extra.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from .. import playbooks
from ..domain.records import Rec, rec_of, text
from ..domain.types import UnitId
from ..domain.units import Tagged
from ..playbooks.definitions import CORE_DEFINITIONS, CORE_FLAG_TESTS, PRECEDENCE
from ..read import read, tag
from ..store import safe_name
from ..text import modal_flags

if TYPE_CHECKING:  # goldset loads only when a build runs
    from goldset.brain import Brain
    from goldset.config import Config

CODES = "BCGXDSER"  # every category goldset builds a reference for; Q is skipped (see above)
MODEL_FLAGS = ("risk", "unclear", "post-award")  # what the model may write; the rest is code's
DEFAULT_CASES = 30
_UNIT = re.compile(r"^\[([^\]]+)\] ")

Line = tuple[str, list[str], list[str]]  # fact, IDs, flags
Found = dict[str, dict[str, list[Line]]]  # main ID -> code -> lines

# --- the source ------------------------------------------------------------------------


def source_text(doc: Tagged, max_block: int = 3000) -> str:
    """The tagged document as a goldset text source.

    goldset's chunker works on blocks: runs of lines between blank lines and `#` headings.
    It cuts only between blocks, when a chunk is full or, at a `## ` heading, once half full.
    So a page starts with `## Page N`, a heading unit starts a new block, and no block grows
    past `max_block` characters (half goldset's default chunk). A unit is one line, so it is
    never cut, and a quote from inside a unit is found verbatim in this text.
    """
    out: list[str] = []
    page, size = None, 0
    for line in doc.text.splitlines():
        m = _UNIT.match(line)
        anchor = doc.anchors.get(UnitId(m[1])) if m else None
        if anchor is not None and anchor.page != page:
            page, size = anchor.page, 0
            out += ["", f"## Page {page}"]
        elif anchor is not None and (anchor.kind == "heading" or size + len(line) > max_block):
            out.append("")
            size = 0
        out.append(line)
        size += len(line) + 1
    return "\n".join(out).lstrip("\n") + "\n"


# --- the prompts -----------------------------------------------------------------------


# How a gold fact is worded. These are goldset's own: the extractor's wording rules are in its STATE task.
_WRITING = """- Keep each fact under 30 words. Use plain words. Never use the | character, not even between an event and its date.
- Write dates as YYYY-MM-DD. Add the time and time zone if the RFP gives them.
- Copy numbers, amounts, and units exactly as the RFP states them."""

_TEMPLATE = """You write the reference ("gold") facts of category {code} for an RFP fact extractor. The reference list is
what the extractor is scored against, so each line must be a fact the extractor should find, and a unit
with no fact of this category must get none.

THE READER
{reader}

THE SOURCE
The source is an RFP cut into units, one per line, each starting with its ID in brackets: [ID] text.
Lines that start with ## Page are page markers, not units. Blank lines mean nothing.

THE CASE
The input is the ID of one unit (the text between its brackets). The output is the gold line(s) for that unit.
Pick units across the whole source. Include units that state a fact of category {code}, and some that look
similar but state none (the output is NONE), so the list shows what to leave out.

CATEGORY
{definition}

A POINT
{point}

OUTPUT
Write one line per fact whose main source is the input unit, in exactly this form:
{code}|fact|IDs|flags
- The first field is {code}. Nothing else is allowed there, no alternates.
- IDs: comma-separated unit IDs without brackets. The first (main) ID is the input unit. Add a neighbouring
  unit's ID only when the fact needs it (a condition, exception, or consequence in the next sentence). Use only
  IDs that are in the source.
- flags: empty, or a comma-separated list of risk, unclear, post-award. Decide each on its own with the tests
  below. Never write mandatory or desirable: code sets them from the unit's own wording. Never write replaced.
- A unit that is unclear still gets its line, with the unclear flag.
- Write NONE, alone, when the unit states no fact of category {code}, or when it only repeats, continues, or
  qualifies a point whose main unit is a neighbouring unit.
- A statement can fit more than one category. Write the line when it fits {code}, even if a category that comes
  earlier in this order also fits: {order}. A prompt for each category is run, and the lines are merged.
- Nothing else: no headings, no explanation, no END line.

FLAG TESTS
{flag_tests}

WRITING
{writing}

EVIDENCE
Quote, character for character, the passage of each unit the line rests on, without the [ID] prefix. For NONE,
quote the unit itself, so the case is checked against what it says."""


def _section(title: str) -> str:
    """One section of the rfp playbook's body, from the line after its title to the next blank line."""
    body = playbooks.load("rfp").body
    marker = f"\n{title}\n"
    start = body.index(marker) + len(marker)
    end = body.find("\n\n", start)
    return body[start : len(body) if end < 0 else end]


def _flag_tests() -> str:
    """The extractor's tests for the flags the model decides, word for word, as in the rfp playbook's system prompt."""
    return "\n".join("- " + CORE_FLAG_TESTS[f] for f in playbooks.load("rfp").flags)


def _writing_rules() -> str:
    return _WRITING


def prompt_text(code: str, cases: int) -> str:
    """The goldset prompt for one category: front matter, then the task."""
    if code not in CODES:
        raise ValueError(f"no reference prompt for category {code!r}; choose from {', '.join(CODES)}")
    body = _TEMPLATE.format(
        code=code, reader=_section("THE READER"), point=_section("A POINT"), definition=CORE_DEFINITIONS[code],
        order=", ".join(PRECEDENCE), flag_tests=_flag_tests(), writing=_writing_rules(),
    )
    return f"---\noutput_format: text\ncases: {cases}\n---\n{body}\n"


# --- accepted cases to gold lines --------------------------------------------------------


def _unit_id(raw: str) -> str:
    return raw.strip().strip("[]").strip()


def _parse(line: str, code: str, case_id: str, *, doc: Tagged) -> tuple[list[str], str, list[str]] | str:
    """(ids, fact, model flags) of one output line, or the reason it is not a gold line."""
    parts = line.split("|")
    if len(parts) > 4:
        return "the fact contains the | character"
    if len(parts) < 3:
        return "not in the form CODE|fact|IDs|flags"
    if parts[0].strip().upper() != code:
        return f"code {parts[0].strip()!r} is not the prompt's code {code}"
    fact = parts[1].strip()
    if not fact:
        return "the fact text is empty"
    ids = [_unit_id(i) for i in parts[2].split(",") if _unit_id(i)]
    if not ids:
        return "no IDs"
    unknown = [i for i in ids if UnitId(i) not in doc.anchors]
    if unknown:
        return f"ID not in the document: {', '.join(unknown)}"
    if UnitId(case_id) in doc.anchors and ids[0] != case_id:
        return f"the main ID {ids[0]} is not the case's unit {case_id}"
    given = [f.strip().lower() for f in (parts[3] if len(parts) > 3 else "").split(",")]
    return ids, fact, [f for f in MODEL_FLAGS if f in given]


def _collect(records: list[Rec], doc: Tagged, codes: str) -> tuple[Found, list[Rec]]:
    """The accepted lines of the records by main ID and code, and the lines refused."""
    found: Found = {}
    rejected: list[Rec] = []
    for rec in records:
        code = text(rec, "prompt_id").upper()
        for raw in text(rec, "expected_output").splitlines():
            line = raw.strip()
            if not line or line.upper() == "NONE":
                continue
            got = _parse(line, code, _unit_id(text(rec, "case_input")), doc=doc) if code in codes else "category not requested"
            if isinstance(got, str):
                rejected.append({"id": text(rec, "id"), "line": line, "reason": got})
                continue
            ids, fact, model_flags = got
            flags = modal_flags(code, doc.anchors[UnitId(ids[0])].text) + model_flags
            found.setdefault(ids[0], {}).setdefault(code, []).append((fact, ids, flags))
    return found, rejected


def _gold_line(code: str, line: Line) -> str:
    fact, ids, flags = line
    return f"{code}|{fact}|{','.join(ids)}|{','.join(flags)}"


def _merged(by_code: dict[str, list[Line]], ranked: list[str]) -> str:
    """One unit's single line under each of several codes as one line with alternates."""
    fact, ids, flags = by_code[ranked[0]][0]
    for code in ranked[1:]:
        _, more_ids, more_flags = by_code[code][0]
        ids = ids + [i for i in more_ids if i not in ids]
        flags = flags + [f for f in more_flags if f not in flags]
    return _gold_line("/".join(ranked), (fact, ids, flags))


def _rank(code: str) -> int:
    return PRECEDENCE.index(code) if code in PRECEDENCE else len(PRECEDENCE)


def to_gold(records: list[Rec], doc: Tagged, codes: str = CODES) -> tuple[list[str], list[Rec]]:
    """Gold lines from golden records (accepted cases), and the lines that were refused, each with its reason.

    A line is refused when its code is not the prompt's, its IDs are missing or not in the document,
    its main ID is not the case's unit, or its fact is empty or holds a `|`. Model flags other than
    risk, unclear and post-award are dropped; mandatory and desirable come from the main unit's text.
    One unit accepted under two codes becomes one line with alternates, the main code chosen by
    `PRECEDENCE`; that merge applies when each code has a single line for the unit, and
    otherwise the lines stay separate. Lines are in document order.
    """
    order = {str(i): n for n, i in enumerate(doc.anchors)}
    found, rejected = _collect(records, doc, codes)
    out: list[tuple[int, int, str]] = []
    for main, by_code in found.items():
        ranked = sorted(by_code, key=_rank)
        if len(ranked) > 1 and all(len(v) == 1 for v in by_code.values()):
            out.append((order[main], 0, _merged(by_code, ranked)))
            continue
        out += [(order[main], r, _gold_line(c, ln)) for r, c in enumerate(ranked) for ln in by_code[c]]
    return [line for _, _, line in sorted(out, key=lambda t: t[:2])], rejected


# --- the build -------------------------------------------------------------------------


def missing_dependency() -> str | None:
    """The first module goldset needs that is not installed (the `evals` extra), else None."""
    import importlib.util

    needed = ("goldset", "langgraph", "langchain", "langchain_openai", "pydantic", "yaml", "jmespath")
    return next((m for m in needed if importlib.util.find_spec(m) is None), None)


def budgeted(cfg: Config, cases: int) -> Config:
    """goldset's settings with the case budgets raised to fit `cases` per category.

    `cases` is each prompt's front-matter target, the number of accepted cases the run aims for.
    The cap on items (`max_items_large` once the source is cut into several chunks, else
    `max_items_per_task`) counts every item ever planned, dropped and failed ones too, and
    also limits what the reconciler may add. At the defaults (14 and 80) a small cap would
    cut the target; a cap equal to the target would leave no room to replace a dropped case.
    So both caps become at least `cases` plus half again (and at least 4). Everything else
    stays as the user's file has it.
    """
    cap = cases + max(4, cases // 2)
    cfg.dataset.max_items_per_task = max(cfg.dataset.max_items_per_task, cap)
    cfg.dataset.max_items_large = max(cfg.dataset.max_items_large, cap)
    return cfg


def _read_jsonl(path: Path) -> list[Rec]:
    if not path.exists():
        return []
    return [rec_of(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_inputs(doc: Tagged, out: Path, codes: str, *, cases: int) -> tuple[Path, Path]:
    """`input/sources/<doc>.md` and `input/prompts/<CODE>.md`; returns the two folders."""
    sources, prompt_dir = out / "input" / "sources", out / "input" / "prompts"
    for d in (sources, prompt_dir):
        d.mkdir(parents=True, exist_ok=True)
    for old in list(sources.glob("*")) + list(prompt_dir.glob("*")):
        old.unlink()
    (sources / f"{safe_name(doc.doc_id)}.md").write_text(source_text(doc), encoding="utf-8")
    for c in codes:
        (prompt_dir / f"{c}.md").write_text(prompt_text(c, cases), encoding="utf-8")
    return sources, prompt_dir


def _checked_codes(codes: str) -> str:
    """`codes` upper-cased without repeats; ValueError when none or one that has no reference prompt."""
    codes = "".join(dict.fromkeys(codes.upper()))
    if not codes or any(c not in CODES for c in codes):
        raise ValueError(f"categories must be some of {CODES} (Q is not supported here); got {codes!r}")
    return codes


def _summary(out: Path, lines: list[str], rejected: list[Rec]) -> Rec:
    """What a build says of itself: counts, coverage and where its files are."""
    build_dir = out / "build"
    cov_file = build_dir / "coverage.json"
    cov = rec_of(json.loads(cov_file.read_text(encoding="utf-8"))) if cov_file.exists() else {}
    counts: dict[str, int] = {}
    for ln in lines:
        code = ln.split("|", 1)[0].split("/")[0]
        counts[code] = counts.get(code, 0) + 1
    by_code: Rec = {k: counts[k] for k in sorted(counts)}
    return {
        "accepted": len(lines),
        "by_code": by_code,
        "rejected": len(rejected),
        "needs_human": len(_read_jsonl(build_dir / "needs_human.jsonl")),
        "coverage": {k.split("@", 1)[0]: rec_of(v).get("ratio") for k, v in cov.items()},
        "gold": str(out / "gold.txt"),
        "rejected_file": str(out / "rejected.jsonl"),
        "report": str(build_dir / "report.md"),
    }


def build_tagged(
    doc: Tagged,
    out_dir: str | Path,
    *,
    codes: str = CODES,
    cases: int = DEFAULT_CASES,
    config: str | Path | None = None,
    brain: Brain | None = None,
    log: Callable[[str], None] = lambda _msg: None,
) -> Rec:
    """Run goldset over a tagged document, write `gold.txt` and `rejected.jsonl`, and say what came out.

    Re-running into the same folder replays goldset's cached model calls. `brain` is for tests.
    """
    from goldset.config import load_config
    from goldset.runner import run

    codes = _checked_codes(codes)
    out = Path(out_dir)
    sources, prompt_dir = write_inputs(doc, out, codes, cases=cases)
    cfg = budgeted(load_config(Path(config) if config else None), cases)
    log(f"{doc.doc_id}: {len(doc.anchors)} units, categories {codes}, {cases} cases each")
    asyncio.run(run(sources, prompt_dir, out / "build", cfg=cfg, brain=brain, log=log))
    lines, rejected = to_gold(_read_jsonl(out / "build" / "golden.jsonl"), doc, codes)
    (out / "gold.txt").write_text("".join(f"{ln}\n" for ln in lines), encoding="utf-8")
    (out / "rejected.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rejected), encoding="utf-8")
    return _summary(out, lines, rejected)


def build(
    path: str | Path,
    out_dir: str | Path,
    *,
    codes: str = CODES,
    cases: int = DEFAULT_CASES,
    config: str | Path | None = None,
    log: Callable[[str], None] = lambda _msg: None,
    doc_id: str | None = None,
) -> Rec:
    """Read and tag the file at `path` (a PDF or any file the reader takes), then `build_tagged` it."""
    codes = _checked_codes(codes)  # refuse a bad category before the file is read
    doc = tag(read(path, doc_id))
    return build_tagged(doc, out_dir, codes=codes, cases=cases, config=config, log=log)
