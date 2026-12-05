"""Where the facts a question's answer needs land in the chat's search results (no answer is written, no model chat call).

A gold file (YAML, evals/search/durham.yaml) lists questions, each with the facts a correct answer needs, named as in the chat
eval: `{doc: 3, text: "piece of the fact's text"}`, which must match exactly one fact. For every question the raw question is
the single query (no breakdown call, no filters) and the whole ranked list is kept, so a needed fact's rank is where the chat
would show it. Variants:

- `words`: the word ranking alone (`chat/search.ranked`).
- `meaning`: the ranking by meaning alone, as the app has it (`chat/vectors.Vectors.near`: fact line, floor 0.3, top 8).
- `current`: what the app does today, the two fused (`chat/search.ranked` with `near`).
- `rich`: a proposal, which lives only here: the fact line also holds the section heading, the document type and, for a
  spoken fact, who spoke and on which side; the top `top` facts by meaning (not 8); a meaning rank counts `weight` times a
  word rank in the fusion; and facts holding an exact term of the question (a buyer's ID like M-1, a number, a section
  number like 3.17, a quoted phrase) come first, in their order.
- `rich-noguard`: `rich` without the exact-term step, to see what it does.

A rank is 1-based over the rows of the list (a unit with no fact is a row, as in the chat's result), None when the fact is not in
the list at all. The app's search is not changed: nothing here writes to the store, the bid is worked on in a copy. With no
embedder only `words` runs. The caller prints what `report` returns.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt

from ..bid.manifest import Bid
from ..chat.points import Documents, source_label
from ..chat.search import FUSION_K, SEARCH_LIMIT, Corpus, Hit, Query, load_corpus, ranked, rows_of, section_of
from ..chat.vectors import MIN_SIMILARITY, Near, Vectors, fact_line
from ..domain.records import Rec, items, recs, rec_of, text
from ..domain.types import Json
from ..ledger import Ledger
from ..llm import Embedder
from ..store import Layout
from .chat_eval import CaseError as CaseError  # raised for a wrong gold fact too; the CLI catches it here
from .chat_eval import copy_bid, locate

VARIANTS = ("words", "meaning", "current", "rich", "rich-noguard")
MEANING_VARIANTS = ("meaning", "current", "rich", "rich-noguard")
KEYS = {"id", "kind", "question", "why", "needs"}
DEFAULT_WEIGHT = 2.0
DEFAULT_TOP = 30
SHORT = 5  # the second cut-off of recall; the first is the chat's default limit (SEARCH_LIMIT)

Vec = npt.NDArray[np.float32]
Ranks = dict[str, int | None]  # needed fact ID -> rank in a variant's list


class EmbedError(RuntimeError):
    """The search by meaning could not run (no key, the API down)."""


@dataclass(frozen=True)
class Question:
    id: str
    kind: str
    text: str
    why: str
    needs: list[Rec]


@dataclass(frozen=True)
class Options:
    weight: float = DEFAULT_WEIGHT  # what a rank by meaning counts, against a word rank, in `rich`
    top: int = DEFAULT_TOP  # facts by meaning in `rich`


@dataclass(frozen=True)
class Metrics:
    questions: int
    recall_5: float  # per question, the share of its needed facts in the first 5, averaged
    recall_10: float
    all_in_10: float  # the share of questions with every needed fact in the first 10
    mrr: float  # over every needed fact: 1 / rank, 0 when absent
    missing: int  # needed facts not in the list at all
    needed: int


@dataclass
class Report:
    bid: str
    options: Options
    variants: list[str]
    skipped: list[str]
    questions: list[Question]
    ranks: dict[str, dict[str, Ranks]] = field(default_factory=dict)  # variant -> question ID -> ranks
    metrics: dict[str, Metrics] = field(default_factory=dict)
    embedded: int = 0  # texts sent to the embedding model


# --- the gold file ----------------------------------------------------------------------------------


def _question(raw: Json, seen: set[str]) -> Question:
    rec = rec_of(raw)
    missing = [k for k in ("id", "question", "needs") if not rec.get(k)]
    if missing:
        raise CaseError(f"a question lacks {', '.join(missing)}: {raw!r}"[:200])
    qid = str(rec["id"])
    if qid in seen:
        raise CaseError(f"two questions are named {qid}")
    seen.add(qid)
    if unknown := set(rec) - KEYS:
        raise CaseError(f"{qid}: unknown key {', '.join(sorted(unknown))}")
    needs = recs(rec, "needs")
    if not needs or len(needs) != len(rec["needs"] if isinstance(rec["needs"], list) else []):
        raise CaseError(f"{qid}: needs is a list of {{doc, text}}")
    return Question(qid, text(rec, "kind"), " ".join(text(rec, "question").split()), text(rec, "why"), needs)


def load(path: str | Path) -> tuple[str, list[Question]]:
    """The bid a gold file is for, and its questions."""
    import yaml

    data = rec_of(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    if not isinstance(data.get("questions"), list) or not data.get("bid"):
        raise CaseError("a gold file needs `bid` and a list of `questions`")
    seen: set[str] = set()
    return str(data["bid"]), [_question(raw, seen) for raw in items(data, "questions")]


def resolve(questions: Sequence[Question], facts: list[Rec]) -> dict[str, list[str]]:
    """Each question's needed facts as IDs, in the order the file names them. A fact that matches none or several fails, naming
    the question."""
    out: dict[str, list[str]] = {}
    for q in questions:
        ids = [locate(facts, w, q.id) for w in q.needs]
        if len(set(ids)) != len(ids):
            raise CaseError(f"{q.id}: two needed facts are the same fact")
        out[q.id] = ids
    return out


# --- the exact-term step ----------------------------------------------------------------------------

_QUOTED = re.compile(r"[\"“]([^\"”]{2,})[\"”]")
_BUYER_ID = re.compile(r"\b[A-Za-z]{1,4}-\d+(?:-\d+)*\b")
_SECTION_NO = re.compile(r"\b\d+\.\d+(?:\.\d+)*\b")
_NUMBER = re.compile(r"(?<![\w.\-])\d[\d,]*(?:\.\d+)?%?")


def exact_terms(question: str) -> list[str]:
    """What a question holds that must be found as written: a quoted phrase, a buyer's ID (M-1, T-4, CS-2026-014), a section
    number (3.17), a number of two or more characters (180, 17.60, 40%). In the order they come."""
    found: list[tuple[int, str]] = []
    for pattern in (_QUOTED, _BUYER_ID, _SECTION_NO, _NUMBER):
        for m in pattern.finditer(question):
            term = (m.group(1) if pattern is _QUOTED else m.group(0)).strip().rstrip(",")
            if len(term) >= 2 and not (pattern is _NUMBER and re.match(r"-\d", question[m.end():])):  # not a date's first part
                found.append((m.start(), term))
    return list(dict.fromkeys(t for _, t in sorted(found)))


def has_term(body: str, term: str) -> bool:
    """Whether `body` holds `term` as written (case ignored), not inside a longer number, word or ID."""
    return re.search(rf"(?<![\w.\-]){re.escape(term)}(?!\w|[.,]\d)", body, re.IGNORECASE) is not None


def guarded(order: Sequence[str], terms: Sequence[str], body: Mapping[str, str]) -> list[str]:
    """`order` with the rows that hold any of `terms` first; each group keeps its order. No terms: unchanged."""
    if not terms:
        return list(order)
    hit = [k for k in order if any(has_term(body.get(k, ""), t) for t in terms)]
    kept = set(hit)
    return hit + [k for k in order if k not in kept]


# --- the variants -----------------------------------------------------------------------------------


def key_of(hit: Hit) -> str:
    """A row's name: its fact's ID, or its unit's when it has no fact."""
    u, f = hit
    return text(f, "fact_id") if f is not None else text(u or {}, "id")


def rich_line(hit: Hit, documents: Documents) -> str:
    """What `rich` embeds for a fact: its line (text and key's words) and where it stands: the section heading, the document
    type and, for a spoken fact, who spoke and on which side."""
    u, f = hit
    assert f is not None
    source = re.sub(r"^d\d+ ", "", source_label(f, documents))
    where = "; ".join(x for x in (section_of(u, f), source) if x)
    return f"{fact_line(f)} [{where}]" if where else fact_line(f)


def words_order(c: Corpus, question: str) -> list[str]:
    return [key_of((u, f)) for _, _, _, u, f in ranked(c, Query(query=question))]


def current_order(c: Corpus, question: str, near: Near) -> list[str]:
    return [key_of((u, f)) for _, _, _, u, f in ranked(c, Query(query=question, near=near))]


def meaning_order(near: Near) -> list[str]:
    return [i for i, _ in sorted(near.items(), key=lambda kv: kv[1])]


def fused(words: Sequence[str], meaning: Sequence[str], *, weight: float, position: Mapping[str, int]) -> list[str]:
    """The two rankings as one (reciprocal rank fusion, as `chat/search._fused`), a rank by meaning counting `weight` times a
    word rank. Equal scores keep the bid's order."""
    score: dict[str, float] = {}
    for rank, k in enumerate(words, start=1):
        score[k] = 1 / (FUSION_K + rank)
    for rank, k in enumerate(meaning, start=1):
        score[k] = score.get(k, 0.0) + weight / (FUSION_K + rank)
    return sorted(score, key=lambda k: (-score[k], position.get(k, 0)))


def _unit(m: Vec) -> Vec:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    return np.asarray(m / np.where(norms == 0, 1, norms), dtype=np.float32)


def near_of(facts: Sequence[str], matrix: Vec, queries: Vec, *, top: int) -> list[Near]:
    """For each query, the facts at least MIN_SIMILARITY alike, the `top` best, by rank (as `Vectors.near`, for any `top`)."""
    out: list[Near] = []
    for sims in queries @ matrix.T:
        order = [int(i) for i in np.argsort(-sims) if sims[i] >= MIN_SIMILARITY][:top]
        out.append({facts[i]: rank for rank, i in enumerate(order, start=1)})
    return out


class Counting:
    """An embedder that counts the texts it is asked to embed."""

    def __init__(self, inner: Embedder) -> None:
        self.inner = inner
        self.model = inner.model
        self.dimensions = inner.dimensions
        self.texts = 0

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.texts += len(texts)
        return await self.inner.embed(texts)


# --- measuring --------------------------------------------------------------------------------------


def ranks_of(order: Sequence[str], needed: Sequence[str]) -> Ranks:
    where = {k: i for i, k in reversed(list(enumerate(order, start=1)))}
    return {n: where.get(n) for n in needed}


def measure(rows: Sequence[Ranks]) -> Metrics:
    """Recall at 5 and at 10 per question (the share of its needed facts there), averaged; the share of questions with all
    of theirs in the first 10; the mean reciprocal rank over every needed fact; and the facts not in the list at all."""
    def share(r: Ranks, k: int) -> float:
        return sum(1 for v in r.values() if v is not None and v <= k) / len(r)

    every = [v for r in rows for v in r.values()]
    n = max(len(rows), 1)
    return Metrics(len(rows), sum(share(r, SHORT) for r in rows) / n, sum(share(r, SEARCH_LIMIT) for r in rows) / n,
                   sum(1 for r in rows if share(r, SEARCH_LIMIT) == 1.0) / n,
                   sum(1 / v for v in every if v) / max(len(every), 1), sum(1 for v in every if v is None), len(every))


@dataclass(frozen=True)
class _Bid:
    corpus: Corpus
    ledger: Ledger
    hits: list[Hit]
    position: dict[str, int]
    body: dict[str, str]  # the text each row is searched for exact terms in


def _bid_of(ledger: Ledger) -> _Bid:
    c = load_corpus(ledger)
    hits = rows_of(c)
    keys = [key_of(h) for h in hits]
    body = {k: text(h[1], "text") if h[1] is not None else text(h[0] or {}, "text") for k, h in zip(keys, hits)}
    return _Bid(c, ledger, hits, {k: i for i, k in enumerate(keys)}, body)


async def _rich_near(b: _Bid, embedder: Embedder, questions: Sequence[Question], *, top: int) -> list[Near]:
    """The `rich` ranking by meaning of every question: one call embeds the rich lines and the questions."""
    facts = [h for h in b.hits if h[1] is not None]
    lines = [rich_line(h, b.corpus.documents) for h in facts]
    got = _unit(np.array(await embedder.embed([*lines, *(q.text or " " for q in questions)]), dtype=np.float32))
    ids = [key_of(h) for h in facts]
    return near_of(ids, got[: len(lines)], got[len(lines):], top=top)


async def _current_near(b: _Bid, vectors: Vectors, questions: Sequence[Question]) -> list[Near]:
    got = await vectors.near(b.ledger.bid.paths, b.corpus.facts, [q.text for q in questions])
    if got is None:
        raise EmbedError("the search by meaning could not run (is the key set, is the embedding model on?)")
    return got


def _orders(b: _Bid, q: Question, *, current: Near | None, rich: Near | None, options: Options) -> dict[str, list[str]]:
    """The ranked list of each variant for one question; those that need the meaning are left out when it is not there."""
    out = {"words": words_order(b.corpus, q.text)}
    if current is not None and rich is not None:
        words = out["words"]
        plain = fused(words, meaning_order(rich), weight=options.weight, position=b.position)
        out["meaning"] = meaning_order(current)
        out["current"] = current_order(b.corpus, q.text, current)
        out["rich"] = guarded(plain, exact_terms(q.text), b.body)
        out["rich-noguard"] = plain
    return out


async def run(store: str | Path, gold: str | Path, embedder: Embedder | None, *, options: Options = Options()) -> Report:
    """Measure every question of `gold` on a copy of its bid. `embedder` None: only `words` runs."""
    bid, questions = load(gold)
    counting = Counting(embedder) if embedder is not None else None
    with tempfile.TemporaryDirectory(prefix="search_eval_") as tmp:
        copy = copy_bid(Path(store), bid, Path(tmp))
        b = _bid_of(Ledger(Bid(Layout(copy), bid)))
        needed = resolve(questions, b.corpus.facts)
        current = rich = None
        if counting is not None:
            current = await _current_near(b, Vectors(counting), questions)
            rich = await _rich_near(b, counting, questions, top=options.top)
    report = Report(bid, options, [], [] if counting else list(MEANING_VARIANTS), questions)
    per: dict[str, dict[str, Ranks]] = {}
    for n, q in enumerate(questions):
        orders = _orders(b, q, current=current[n] if current else None, rich=rich[n] if rich else None, options=options)
        for variant, order in orders.items():
            per.setdefault(variant, {})[q.id] = ranks_of(order, needed[q.id])
    report.ranks = per
    report.variants = [v for v in VARIANTS if v in per]
    report.metrics = {v: measure(list(per[v].values())) for v in report.variants}
    report.embedded = counting.texts if counting else 0
    return report


# --- the report -------------------------------------------------------------------------------------


def _cell(r: Ranks) -> str:
    return " ".join("-" if v is None else str(v) for v in r.values())


def _in_top(rank: int | None) -> bool:
    return rank is not None and rank <= SEARCH_LIMIT


def lost(report: Report, qid: str) -> int:
    """Needed facts in the first 10 of `current` that `rich` has pushed out."""
    if "current" not in report.ranks or "rich" not in report.ranks:
        return 0
    was, now = report.ranks["current"][qid], report.ranks["rich"][qid]
    return sum(1 for k, v in was.items() if _in_top(v) and not _in_top(now[k]))


def metrics_table(report: Report) -> str:
    head = f"{'variant':13} {'R@5':>6} {'R@10':>6} {'all in 10':>10} {'MRR':>6} {'missing':>9}"
    rows = [f"{v:13} {m.recall_5:6.2f} {m.recall_10:6.2f} {m.all_in_10:10.2f} {m.mrr:6.3f} {m.missing:>4}/{m.needed:<4}"
            for v, m in report.metrics.items()]
    return "\n".join([head, *rows])


def question_table(report: Report) -> str:
    """One row per question: the rank of each needed fact (in the order the gold file names them) under each variant; "-" is
    not in the list. `LOST n` marks a question where `rich` pushes n needed facts out of the first 10 that `current` has there."""
    width = max((len(q.id) for q in report.questions), default=8)
    head = f"{'question':{width}} " + " ".join(f"{v:>18}" for v in report.variants)
    lines = [head]
    for q in report.questions:
        cells = " ".join(f"{_cell(report.ranks[v][q.id]):>18}" for v in report.variants)
        mark = f"  LOST {n}" if (n := lost(report, q.id)) else ""
        lines.append(f"{q.id:{width}} {cells}{mark}")
    return "\n".join(lines)


def report_text(report: Report) -> str:
    n = sum(len(q.needs) for q in report.questions)
    out = [f"{len(report.questions)} questions, {n} needed facts, bid {report.bid}; ranks are over the rows of the whole list "
           f"(10 is the chat's default limit); weight {report.options.weight:g}, top {report.options.top}", "",
           metrics_table(report), "", question_table(report)]
    if report.skipped:
        out += ["", f"Skipped (no embedding key): {', '.join(report.skipped)}. Only the word ranking was measured."]
    else:
        out += ["", f"Texts embedded (rich fact lines and questions, plus any fact line not yet in the bid's vectors): {report.embedded}"]
    return "\n".join(out)


def as_json(report: Report) -> dict[str, object]:
    return {"bid": report.bid, "weight": report.options.weight, "top": report.options.top, "variants": report.variants,
            "skipped": report.skipped, "embedded": report.embedded,
            "metrics": {v: m.__dict__ for v, m in report.metrics.items()},
            "questions": [{"id": q.id, "kind": q.kind, "question": q.text, "why": q.why, "needs": q.needs,
                           "ranks": {v: report.ranks[v][q.id] for v in report.variants}} for q in report.questions]}
