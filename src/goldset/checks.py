"""Code checks that run before any model judges a candidate. They are cheap and never wrong
about what they check: quotes must be in the source, pointers must resolve to the cited value."""

import json
import re
import unicodedata

from .query import QueryError, run_query, same_result
from .schemas import Candidate, Evidence, Item, Source, Task
from .sources import resolve_pointer

_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "})


def normalize(text: str) -> str:
    """Compare text the way a reader would: same characters, any whitespace, straight quotes."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).translate(_QUOTES)).strip()


def _same_value(cited: str, actual: object) -> bool:
    try:
        return bool(json.loads(cited) == actual)
    except ValueError:
        return cited.strip() == str(actual)  # model wrote a bare string without quotes


def _check_quote(n: int, ev: Evidence, haystack: str) -> str | None:
    if not ev.quote or not ev.quote.strip():
        return f"evidence {n}: quote missing: text sources need a quote"
    if normalize(ev.quote) not in haystack:
        return f"evidence {n}: quote not verbatim: {ev.quote[:120]!r} is not in the source"
    return None


def _check_query(n: int, ev: Evidence, source: Source) -> str | None:
    """A computed fact: re-run it, the cited result must be exactly what the data gives."""
    query = ev.query
    assert query is not None
    try:
        actual = run_query(source.data, query)
    except QueryError as e:
        return f"evidence {n}: query failed: {query!r}: {e}"
    try:
        cited = json.loads(ev.result_json or "")
    except ValueError:
        return f"evidence {n}: query result missing: cite the tool's JSON result for {query!r}"
    if not same_result(cited, actual):
        return f"evidence {n}: query result mismatch: {query!r} gives {json.dumps(actual)[:200]}, not {ev.result_json}"
    return None


def _check_pointer(n: int, ev: Evidence, source: Source) -> str | None:
    if ev.pointer is None:
        return f"evidence {n}: pointer missing: JSON sources need a pointer or a query"
    try:
        actual = resolve_pointer(source.data, ev.pointer)
    except KeyError:
        return f"evidence {n}: pointer not found: {ev.pointer!r} does not exist"
    if ev.value_json is not None and not _same_value(ev.value_json, actual):
        return f"evidence {n}: value mismatch: {ev.pointer} is {json.dumps(actual)}, not {ev.value_json}"
    return None


def _check_evidence(n: int, ev: Evidence, source: Source, *, haystack: str) -> str | None:
    if source.kind == "text":
        return _check_quote(n, ev, haystack)
    if ev.query is not None:
        return _check_query(n, ev, source)
    return _check_pointer(n, ev, source)


def _check_shape(cand: Candidate, item: Item, task: Task) -> list[str]:
    """Is the candidate complete, in the task's format, and does it cite anything at all?"""
    errors: list[str] = []
    if not cand.expected_output.strip():
        errors.append("expected_output is empty")
    if task.mode == "cases" and not cand.case_input.strip():
        errors.append("case_input is empty but the task is in cases mode")
    if task.output_format == "json":
        try:
            json.loads(cand.expected_output)
        except json.JSONDecodeError as e:
            errors.append(f"expected_output is not valid JSON ({e.msg} at char {e.pos})")
    if not cand.evidence and item.case_type != "unanswerable":
        errors.append("no evidence given")
    return errors


def check_candidate(cand: Candidate, item: Item, task: Task, *, source: Source, accepted_inputs: list[str]) -> list[str]:
    errors = _check_shape(cand, item, task)
    haystack = normalize(source.text) if source.kind == "text" else ""
    checked = (_check_evidence(n, ev, source, haystack=haystack) for n, ev in enumerate(cand.evidence, 1))
    errors += [e for e in checked if e is not None]
    if item.aggregate and source.kind == "json" and not any(ev.query for ev in cand.evidence):
        errors.append("computed evidence missing: an aggregate case must cite the query_json query and result behind each number")
    if task.mode == "cases" and normalize(cand.case_input).lower() in {normalize(x).lower() for x in accepted_inputs}:
        errors.append("case_input duplicates an accepted case")
    return errors
