"""The per-document extraction: one round of calls on one cached prefix, then votes, facts and the report.

Round 1, all on the same prefix (system prompt and document): LABEL `votes` times, STATE once, CHECK once and
XREF once. Nothing else runs per document: grouping of repeated points happens once per bid, and the section
summaries after the bid is built.

A fact is a coded unit with the units that continue it (facts.py). The facts do not depend on the model's
wording: the list of candidate facts, and the identity of each, come from the units and the votes. Two runs
still differ on the code of about one unit in ten (trial, 2026-11-18): a document's result is stored and
shown again, not regenerated.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..domain.ids import prompt_hash
from ..domain.types import Json, UnitId
from ..domain.units import Tagged, Unit
from ..llm import CallLog, LLMClient
from ..playbooks import Playbook
from . import facts as _facts
from . import xref
from ..llm import cost
from .calls import CallRecord, CallResult, CallSpec, Cover, Executor
from .check import CHECK_TASK, CheckLine, parse_check
from .config import Config
from .label import (KEY_LAYER, LABEL_LAYER, MENTIONS_LAYER, NO_ANSWER, NOTHING, KeyValue, Label, Names, Voted, answered, key_task,
                    label_task, mentions_task, parse_keys, parse_labels, parse_mentions, vote)
from .label import covered as label_covered
from .label_json import (Shape, covered_json, label_schema, label_task_json, parse_keys_json, parse_labels_json,
                         parse_mentions_json)
from .state import covered as state_covered
from .state import Parsed, parse_statements, state_task

# Part of the key a stored result is found by. Change it whenever the prompts or the way the document is cut
# into units change: a result stored under another version is not reused.
# x-1: the first version of the new pipeline. Its prompts are those of units-9 byte for byte; a result stores its
#      facts' call as `origin` (it was `source_call`), and holds no per-document groups or summaries.
# x-2: LABEL also lists the names each unit mentions (people, organisations, teams, systems, workstreams), voted by
#      majority; a fact stores what its units mention as `mentions` (domain/names.py joins the names of a bid).
# x-3: a picture in a Word or PDF file is a unit (`p3.f1`, text `(picture)` or `(picture: <alt text>)`); the IDs of
#      the text around it do not change (DECISIONS 1.14). The prompts are those of x-2.
# x-4: a picture is read (PICTURE, extract/pictures.py): its unit says what it is, `(picture, diagram: <title>)`, and
#      each line of its reading is a `reading` unit after it (`p3.f1.1`), labelled like any unit (DECISIONS 1.15).
# x-5: a picture unit is never a fact, and a reading line whose words all stand inside another line of the same
#      reading is not a unit (DECISIONS 1.15). The prompts are those of x-4.
# x-6: a STATE line is `ID|statement|IDs`: the statement names the other units it took a figure, a name or a condition
#      from; a fact stores the ones it kept as `uses`, and the report lists the statements refused and why.
# x-8: the document text a reading shares has a line `== <block> · <kind>[ · names the proposal's parts]` before the unit where
#      each block of a buyer's base document starts (what the block is for, from BLOCKS); units and IDs are unchanged. x-7 is
#      skipped on purpose: readings an abandoned change stored under it still exist and must not be reused.
# x-9: workbook workings read: a workbook's formulas, input rules, shading and protection are `(workbook)` sentences on a
#      page after its last sheet, and a formula cell reads `(calculated)` (DECISIONS 1.17); the IDs of the sheets'
#      units do not change. Example flag: a worked example is its own fact, flagged `example`. Keys name the most
#      specific thing.
VERSION = "x-9"
SPLIT_VERSION = VERSION + "+split"  # the version a result made with Config.layers == "split" is stored under
JSON_VERSION = VERSION + "+json-"  # and one made with Config.output == "json", followed by the schema shape


@dataclass(frozen=True)
class Carry:
    """What a reissue keeps from the document it replaces: LABEL and STATE ask only about `only`; the votes of
    the other units are `voted`, `statements` holds the statements already written for their coded units, and
    `named` the units those statements use."""

    only: Sequence[str]
    voted: Mapping[str, Voted] = field(default_factory=dict)
    statements: Mapping[str, str] = field(default_factory=dict)
    named: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Job:
    """What is asked of one extraction besides the document and the playbook."""

    deal_id: str
    cfg: Config = Config()
    run_id: str | None = None
    known_keys: Mapping[str, str] | None = None  # the keys the bid's other documents use (see label.key_rules)
    hold_section_refs: bool = False  # a section reference with no target here is held for RELATE, not a Q fact
    carry: Carry | None = None
    log: CallLog | None = None
    model: str = ""  # what the call log prices the calls at


@dataclass
class Result:
    run_id: str
    facts: list[dict[str, Json]]
    report: dict[str, Json]
    units: Tagged | None = None
    labels: list[dict[str, Json]] = field(default_factory=list)  # every unit with its votes, coded or not
    held_refs: list[dict[str, Json]] = field(default_factory=list)  # {unit, text, rule}: held back for RELATE
    section_units: list[str] = field(default_factory=list)  # units with a reference to a section (RELATE candidates)
    alignment: dict[str, Json] = field(default_factory=dict)  # a reissue's `alignment.json`; empty for any other run
    prompts: dict[str, str] = field(default_factory=dict)  # which wording of each call gave the answers (`prompt_hashes`)
    carried_prompts: dict[str, list[str]] = field(default_factory=dict)  # a reissue: the wordings the votes it kept came from


# --- the plan: which calls ------------------------------------------------------------------


def chunk_ids(anchors: Mapping[UnitId, Unit], ids: Sequence[str], size: int) -> list[list[str]]:
    """Whole pages of the given unit IDs (in document order), about `size` units per call."""
    want = set(ids)
    out: list[list[str]] = [[]]
    page = None
    for a in anchors.values():
        if a.id not in want:
            continue
        if a.page != page and len(out[-1]) >= size:
            out.append([])
        page = a.page
        out[-1].append(a.id)
    return [c for c in out if c]


def chunks(doc: Tagged, size: int) -> list[list[str]]:
    """Whole pages, in order, about `size` units per call."""
    return chunk_ids(doc.anchors, list(doc.anchors), size)


def version_for(cfg: Config) -> str:
    """The extraction version a result made with these settings is stored under: the joined result's is `VERSION`
    itself, a split one's has the mode in it, so the two are never taken for each other."""
    if cfg.output == "json":
        return JSON_VERSION + cfg.json_shape
    return SPLIT_VERSION if cfg.layers == "split" else VERSION


@dataclass
class _Plan:
    """The calls of the round, in the order they are sent, and how many of each kind."""

    specs: list[CallSpec]
    layer_parts: list[tuple[str, int, list[str]]]  # (layer, vote number, unit IDs) of each LABEL, KEY and MENTIONS call
    state_parts: list[list[str]]
    check: bool
    xref: bool
    split: bool = False


@dataclass(frozen=True)
class _Layer:
    """One kind of call over the units: its name, how many times it is asked, its task and its coverage check."""

    name: str  # LABEL, KEY, MENTIONS: the purpose and the task's first line
    votes: int
    task: Callable[[Sequence[str]], str]
    cover: Cover
    schema: Callable[[Sequence[str]], dict[str, object]] | None = None  # JSON output: the schema of a call over these units


def _layers(pb: Playbook, job: Job) -> list[_Layer]:
    cfg = job.cfg
    if cfg.output == "json":  # one call answers the label, the key and the names, as JSON
        shape = cfg.json_shape
        return [_Layer("LABEL", cfg.votes, lambda ids: label_task_json(ids, pb, shape, keys=cfg.keys, known=job.known_keys),
                       lambda text, units: covered_json(text, units, pb, shape=shape),
                       lambda ids: label_schema(ids, pb, shape, keys=cfg.keys))]
    if cfg.layers != "split":  # one call answers the label, the key and the names
        return [_Layer("LABEL", cfg.votes, lambda ids: label_task(ids, pb, keys=cfg.keys, known=job.known_keys),
                       lambda text, units: label_covered(text, units, pb))]
    out = [_Layer("LABEL", cfg.votes, lambda ids: label_task(ids, pb, keys=False), lambda text, units: label_covered(text, units, pb))]
    if cfg.keys:
        out.append(_Layer("KEY", cfg.key_votes, lambda ids: key_task(ids, pb, known=job.known_keys), answered))
        out.append(_Layer("MENTIONS", cfg.mention_votes, mentions_task, answered))
    return out


def _layer_specs(parts: Sequence[Sequence[str]], pb: Playbook, job: Job) -> tuple[list[CallSpec], list[tuple[str, int, list[str]]]]:
    cfg = job.cfg
    specs, wanted = [], []
    for layer in _layers(pb, job):
        for vote_no in range(1, layer.votes + 1):
            for k, ids in enumerate(parts, start=1):
                specs.append(CallSpec(f"{layer.name}{k}#{vote_no}", layer.name.lower(), layer.task(ids), cfg.label_max_output_tokens,
                                      tuple(ids), cover=layer.cover, schema=layer.schema(ids) if layer.schema else None))
                wanted.append((layer.name, vote_no, list(ids)))
    return specs, wanted


def _state_specs(parts: Sequence[Sequence[str]], pb: Playbook, job: Job) -> list[CallSpec]:
    return [
        CallSpec(f"STATE{k}", "state", state_task(ids, pb), job.cfg.state_max_output_tokens, tuple(ids), cover=state_covered)
        for k, ids in enumerate(parts, start=1)
    ]


STAND_IN_IDS = ("p1.1", "p1.2")
STAND_IN_KEYS = {"proposal.due": "2027-01-01"}


def prompt_hashes(pb: Playbook, job: Job) -> dict[str, str]:
    """Which wording each kind of call of this run is sent: the system prompt, and each task rendered for stand-in units
    (and a stand-in known key, so the sentence that lists them counts) with the run's settings. Recorded in the result's
    `meta.json`; the same for every document read with the same playbook, settings and prompts."""
    cfg = job.cfg
    stand_in = Job(job.deal_id, cfg, known_keys=STAND_IN_KEYS)
    out = {"system": prompt_hash(pb.system())}
    for layer in _layers(pb, stand_in):
        schema = layer.schema(STAND_IN_IDS) if layer.schema else None
        out[layer.name.lower()] = prompt_hash(layer.task(STAND_IN_IDS), *([json.dumps(schema)] if schema else []))
    if cfg.statements and "STATE" in pb.calls:
        out["state"] = prompt_hash(state_task(STAND_IN_IDS, pb))
    if cfg.check and "CHECK" in pb.calls:
        out["check"] = prompt_hash(CHECK_TASK)
    if cfg.xref and "XREF" in pb.calls:
        out["xref"] = prompt_hash(xref.TASK)
    return out


def _plan(doc: Tagged, pb: Playbook, job: Job) -> _Plan:
    cfg = job.cfg
    only = job.carry.only if job.carry else None
    ids = list(doc.anchors) if only is None else only
    label_parts = chunk_ids(doc.anchors, ids, cfg.units_per_label_call)
    asks_state = cfg.statements and "STATE" in pb.calls
    state_parts = chunk_ids(doc.anchors, ids, cfg.units_per_state_call) if asks_state else []
    specs, wanted = _layer_specs(label_parts, pb, job)
    specs += _state_specs(state_parts, pb, job)
    check = cfg.check and "CHECK" in pb.calls
    cross = cfg.xref and "XREF" in pb.calls
    if check:
        specs.append(CallSpec("CHECK", "check", CHECK_TASK, cfg.check_max_output_tokens, effort="medium"))
    if cross:
        specs.append(CallSpec("XREF", "xref", xref.TASK, cfg.xref_max_output_tokens, effort="medium"))
    return _Plan(specs, wanted, state_parts, check, cross, cfg.layers == "split" and cfg.keys)


# --- the answers ----------------------------------------------------------------------------


@dataclass
class _Answers:
    passes: list[dict[str, Label]]
    key_passes: list[dict[str, KeyValue]]
    mention_passes: list[dict[str, Names]]
    statements: dict[str, str]
    named: dict[str, tuple[str, ...]]  # the units each statement names (STATE's `ID|statement|IDs`)
    check_lines: list[CheckLine]
    xres: xref.Result


def _cross_references(doc: Tagged, text: str, asked: bool) -> xref.Result:
    """The model finds the references, code verifies them. Never raises: a run without XREF facts is still a
    run, and the report says why there are none."""
    if not asked:
        return xref.Result()
    try:
        return xref.analyse(doc, text)
    except Exception as e:  # a bug in verification must not cost the run
        return xref.Result(status="error", error=f"{type(e).__name__}: {e}")


def _read_layers(plan: _Plan, results: Sequence[CallResult], *, pb: Playbook, job: Job) -> tuple[
        list[dict[str, Label]], list[dict[str, KeyValue]], list[dict[str, Names]]]:
    """The label, key and name answers of each pass. A joined LABEL answer holds all three; split, each layer's own."""
    cfg = job.cfg
    keys_n, names_n = (cfg.key_votes, cfg.mention_votes) if plan.split else (cfg.votes, cfg.votes)
    passes: list[dict[str, Label]] = [{} for _ in range(cfg.votes)]
    key_passes: list[dict[str, KeyValue]] = [{} for _ in range(keys_n)]
    mention_passes: list[dict[str, Names]] = [{} for _ in range(names_n)]
    for (layer, vote_no, ids), result in zip(plan.layer_parts, results):
        if layer == "LABEL" and cfg.output == "json":
            shape: Shape = cfg.json_shape
            passes[vote_no - 1].update(parse_labels_json(result.text, ids, pb, shape=shape))
            key_passes[vote_no - 1].update(parse_keys_json(result.text, ids, shape=shape))
            mention_passes[vote_no - 1].update(parse_mentions_json(result.text, ids, shape=shape))
            continue
        if layer == "LABEL":
            passes[vote_no - 1].update(parse_labels(result.text, ids, pb))
        if layer == "KEY":
            key_passes[vote_no - 1].update(parse_keys(result.text, ids, at=1))
        if layer == "MENTIONS":
            mention_passes[vote_no - 1].update(parse_mentions(result.text, ids, at=1))
        if layer == "LABEL" and not plan.split:
            key_passes[vote_no - 1].update(parse_keys(result.text, ids))
            mention_passes[vote_no - 1].update(parse_mentions(result.text, ids))
    return passes, key_passes, mention_passes


def _answers(plan: _Plan, results: Sequence[CallResult], doc: Tagged, *, pb: Playbook, job: Job) -> _Answers:
    n_label, n_state = len(plan.layer_parts), len(plan.state_parts)
    passes, key_passes, mention_passes = _read_layers(plan, results[:n_label], pb=pb, job=job)
    statements: dict[str, str] = {}
    named: dict[str, tuple[str, ...]] = {}
    for ids, result in zip(plan.state_parts, results[n_label:n_label + n_state]):
        parsed = parse_statements(result.text, ids, pb)
        statements.update(parsed.statements)
        named.update(parsed.named)
    rest = list(results[n_label + n_state:])
    check_lines = parse_check(rest.pop(0).text, doc.anchors) if plan.check else []
    xres = _cross_references(doc, rest.pop(0).text if plan.xref else "", plan.xref)
    return _Answers(passes, key_passes, mention_passes, statements, named, check_lines, xres)


# --- the result -----------------------------------------------------------------------------


def _counts(items: Iterable[str]) -> dict[str, Json]:
    return {k: n for k, n in Counter(items).items()}


def _label_rows(doc: Tagged, voted: Mapping[str, Voted]) -> list[dict[str, Json]]:
    rows: list[dict[str, Json]] = []
    for uid, u in doc.anchors.items():
        v = voted[uid]
        rows.append({
            "id": uid, "page": u.page_label, "section": u.section, "text": u.text, "label": v.label, "also": v.also,
            "flags": [*v.flags], "votes": [*v.votes], "key": v.key, "value": v.value, "key_votes": [*v.key_votes],
            "speaker": u.speaker, "side": u.side,
        })
        if v.mentions:
            rows[-1]["mentions"] = [*v.mentions]
    return rows


def _cache_hit(records: Sequence[CallResult]) -> float | None:
    later = [r.record for r in records[1:] if r.record.usage.input_tokens]
    sent = sum(c.usage.input_tokens for c in later)
    return round(sum(c.usage.cached_tokens for c in later) / sent, 3) if sent else None


def _report(doc: Tagged, pb: Playbook, job: Job, *, run_id: str, facts: Sequence[Mapping[str, Json]],
            voted: Mapping[str, Voted], groups: Sequence[_facts.Group]) -> dict[str, Json]:
    labelled = [f for f in facts if f["category"] != "Q"]
    unanswered = sum(v == NO_ANSWER for x in voted.values() for v in x.votes)
    return {
        "pipeline": VERSION, "run_id": run_id, "deal_id": job.deal_id, "doc_id": doc.doc_id,
        "pages": doc.pages, "ids": len(doc.anchors), "facts": len(facts),
        "by_category": _counts(str(f["category"]) for f in facts),
        "by_status": _counts(str(f["status"]) for f in facts),
        "votes": job.cfg.votes,
        **_layers_report(job),
        "units_coded": sum(v.label in pb.codes for v in voted.values()),
        "units_continuing": sum(len(g.ids) - 1 for g in groups),
        "units_without_a_point": sum(v.label in (NOTHING, NO_ANSWER) for v in voted.values()),
        "units_unanswered_votes": unanswered,
        "facts_votes_agreed": sum(g.voted.agreed for g in groups),
        "facts_votes_split": sum(not g.voted.agreed for g in groups),
        "facts_with_statement": sum(f["text_from"] == "model" for f in labelled),
        "facts_in_rfp_words": sum(f["text_from"] == "rfp" for f in labelled),
        "playbook": pb.key,
    }


def _layers_report(job: Job) -> dict[str, Json]:
    """Which mode ran, for a split run: each layer's prompt version and its number of votes. A joined run (the default)
    adds nothing to its report, which stays as it was before the mode existed: no `mode` means joined."""
    cfg = job.cfg
    if cfg.output == "json":
        return {"output": "json", "json_shape": cfg.json_shape}
    if cfg.layers != "split":
        return {}
    layers: dict[str, Json] = {"label": LABEL_LAYER}
    if cfg.keys:
        layers.update({"key": KEY_LAYER, "mentions": MENTIONS_LAYER})
    return {"mode": "split", "layers": layers, "key_votes": cfg.key_votes, "mention_votes": cfg.mention_votes}


def _by_layer(calls: Sequence[CallRecord], model: str) -> dict[str, Json]:
    """Calls, tokens, estimated dollars and call seconds of each kind of LABEL call (label, key, mentions)."""
    out: dict[str, Json] = {}
    for kind in dict.fromkeys(c.kind for c in calls if c.kind in ("label", "key", "mentions")):
        mine = [c for c in calls if c.kind == kind]
        dollars = [cost(c.usage, model) for c in mine]
        writes = sum(c.usage.cache_write_tokens for c in mine)
        out[kind] = {
            "calls": len(mine), "input_tokens": sum(c.usage.input_tokens for c in mine),
            "cached_tokens": sum(c.usage.cached_tokens for c in mine), "output_tokens": sum(c.usage.output_tokens for c in mine),
            "cost": None if any(d is None for d in dollars) else round(sum(d or 0.0 for d in dollars), 6),
            "model_seconds": round(sum(c.model_seconds for c in mine), 2),
            "incomplete": [c.name for c in mine if c.status == "incomplete"],
            "failed": [c.name for c in mine if c.status == "failed"],
            **({"cache_write_tokens": writes} if writes else {}),
        }
    return out


def _call_report(ex: Executor, results: Sequence[CallResult], seconds: float, *, model: str, split: bool) -> dict[str, Json]:
    calls = ex.records
    return {
        **({"by_layer": _by_layer(calls, model)} if split else {}),
        "seconds": {"total": round(seconds, 2)},
        "cache_hit_calls_2_to_n": _cache_hit(results),
        "output_tokens": sum(c.usage.output_tokens for c in calls),
        "failed_calls": [c.name for c in calls if c.status == "failed"],
        "cut_calls": [c.name for c in calls if c.status == "partial"],
        "incomplete_calls": [c.name for c in calls if c.status == "incomplete"],
        "retried_calls": [c.name for c in calls if c.retries],
        "calls": [c.to_json() for c in calls],
    }


def _new_run_id() -> str:
    return f"run_{datetime.now(timezone.utc):%Y_%m_%d}_{uuid.uuid4().hex[:6]}"


def _cache_key(system: str, doc: Tagged) -> str:
    return "fx-" + hashlib.sha256((system + doc.text).encode()).hexdigest()[:24]


def _vote_all(doc: Tagged, pb: Playbook, job: Job, *, answers: _Answers) -> dict[str, Voted]:
    units = list(doc.anchors)
    carried = job.carry.voted if job.carry else {}
    keyed = job.cfg.keys
    fresh = vote(answers.passes, [u for u in units if u not in carried], pb, keys=answers.key_passes if keyed else None,
                 mentions=answers.mention_passes if keyed else None)
    return {u: carried[u] if u in carried else fresh[u] for u in units}


async def extract(doc: Tagged, pb: Playbook, client: LLMClient, *, job: Job) -> Result:
    """One document through one playbook: the facts, the labels of every unit, and the report."""
    t0 = time.monotonic()
    run_id = job.run_id or _new_run_id()
    system = pb.system()
    ex = Executor(client, job.cfg, system=system, document=doc.text, cache_key=_cache_key(system, doc),
                  model=job.model, log=job.log)
    plan = _plan(doc, pb, job)
    results = await ex.run_round(plan.specs)
    answers = _answers(plan, results, doc, pb=pb, job=job)
    held = xref.hold_section_refs(answers.xres) if job.hold_section_refs else []
    voted = _vote_all(doc, pb, job, answers=answers)
    groups = _facts.group(voted, list(doc.anchors), pb)
    carry = job.carry or Carry(())
    statements = Parsed({**carry.statements, **answers.statements}, {**carry.named, **answers.named})
    records = _facts.label_records(groups, doc, statements, deal_id=job.deal_id, run_id=run_id, pb=pb, voted=voted)
    refused = _facts.refusals(records)
    records += _facts.q_records(answers.check_lines, answers.xres, doc, deal_id=job.deal_id, run_id=run_id)
    facts = [r.to_json() for r in records]
    _facts.mark_conflicts(facts)
    report = _report(doc, pb, job, run_id=run_id, facts=facts, voted=voted, groups=groups)
    report.update(_call_report(ex, results, time.monotonic() - t0, model=job.model, split=job.cfg.layers == "split"))
    report["statements_refused"] = [*refused]
    report["xref"] = answers.xres.report()
    report["xref_conflicts"] = len(answers.xres.problems)
    return Result(run_id, facts, report, doc, _label_rows(doc, voted), held, list(answers.xres.section_units),
                  prompts=prompt_hashes(pb, job))
