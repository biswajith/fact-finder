"""The command line: one function for each subcommand, and tables that say which command has which arguments.

    fact-extractor tag|anchors FILE        what the model reads of a file
    fact-extractor extract FILE            read one file as a bid of one document
    fact-extractor bid create|add|speakers|show|run
    fact-extractor cards run --bid ID      write the Overview cards that have no answer or a stale one (spends API tokens)
    fact-extractor web [--port] [--reload] the chat workspace
    fact-extractor eval score|bid|chat|conflicts|policy|cards|home|search|matrix|outline|stability|check
    fact-extractor eval label-sample|label-annotate|labels|label-review|label-merge   the unit label set (docs/unit-labels.md)
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .bid import intake, upload
from .bid.build import build
from .bid.manifest import Bid, BidDocument, create_bid, slug
from .bid.order import issue_order
from .bid.steps import StepEvent
from .chat.agent import Agent
from .domain.records import Rec, items, rec_list, strs
from .domain.units import Tagged
from .eval.chat_eval import Result
from .eval.label_score import Prediction
from .extract import Config
from .extract.pictures import PictureReader
from .ledger import Ledger
from .llm import LLMClient, providers
from .playbooks import Playbook
from .playbooks import load as load_playbook
from .read import read, tag
from .settings import PROVIDERS, Settings, apply_dotenv, export_runs_dir

DEFAULT_PORT = 8765
Run = Callable[[argparse.Namespace, Settings], int]
Setup = Callable[[argparse.ArgumentParser], None]


def load_env(path: str = ".env") -> None:
    """Read KEY=value lines from `path` into the environment, without overriding what is already set."""
    apply_dotenv(path)


def _doc_id(args: argparse.Namespace) -> str:
    return str(args.doc_id or Path(str(args.file)).stem)


def _store(args: argparse.Namespace, settings: Settings) -> Path:
    return Path(str(args.store)) if args.store else settings.runs_dir


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


# --- tag, anchors -------------------------------------------------------------------------------


def _tagged(args: argparse.Namespace) -> Tagged:
    return tag(read(str(args.file), _doc_id(args)))


def run_tag(args: argparse.Namespace, settings: Settings) -> int:
    sys.stdout.write(_tagged(args).text)
    return 0


def run_anchors(args: argparse.Namespace, settings: Settings) -> int:
    doc = _tagged(args)
    for u in doc.anchors.values():
        print(json.dumps({"doc_id": doc.doc_id, **dataclasses.asdict(u)}))
    return 0


# --- extract ------------------------------------------------------------------------------------


def _write_out(out: str, facts: list[Rec], report: Rec, *, report_path: str | None) -> None:
    text = json.dumps(facts, indent=2)
    if out == "-":
        print(text)
    else:
        Path(out).write_text(text, encoding="utf-8")
    if report_path:
        Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")


def _one_document_bid(args: argparse.Namespace, root: Path) -> tuple[Bid, BidDocument]:
    """The bid of one document that `extract FILE` makes (a single RFP is a bid with one document): its ID is the document's
    slug, and a second `extract` of the same file finds the same bid."""
    from .store import Layout

    layout, path, doc_id = Layout(root), Path(str(args.file)), _doc_id(args)
    existing = Bid(layout, slug(doc_id))
    if existing.exists():
        for d in existing.manifest().documents:
            if d.doc_id == doc_id:
                return existing, d
    bid = create_bid(layout, doc_id, str(args.deal_id))
    d = intake.add_document(bid, path.read_bytes(), path.name)
    return bid, intake.update_document(bid, d.no, doc_id=doc_id, playbook="rfp", confirmed=True)


def _pictures(args: argparse.Namespace, settings: Settings) -> PictureReader:
    """The reader of a document's pictures (DECISIONS 1.15), keeping its readings in the runs folder."""
    from .store import Layout

    return PictureReader(providers.picture(settings, args.model), Layout(_store(args, settings)))


def _extract_config(args: argparse.Namespace) -> Config:
    cfg = Config(votes=int(args.votes), statements=not args.no_statements, check=not args.no_check, xref=not args.no_xref)
    return dataclasses.replace(cfg, max_parallel=int(args.parallel)) if args.parallel else cfg


def _extract_summary(r: Rec) -> str:
    seconds = r.get("seconds")
    total = seconds.get("total") if isinstance(seconds, dict) else None
    return (f"{r['facts']} facts from {r['ids']} units in {total} s: {r['facts_votes_agreed']} with all {r['votes']} votes agreed, "
            f"{r['facts_votes_split']} split; {r['output_tokens']} output tokens, cache hit {r['cache_hit_calls_2_to_n']}, "
            f"failed calls {r['failed_calls']}, cut calls {r['cut_calls']}, incomplete calls {r['incomplete_calls']}, "
            f"{len(items(r, 'retried_calls'))} retried")


def run_extract(args: argparse.Namespace, settings: Settings) -> int:
    """Read one file as a bid of one document, store the result, and build the bid's fact list; or show the stored result."""
    from .bid import process
    from .eval.stability import diff
    from .extract import VERSION
    from .store import Layout, ResultKey, ResultStore, version_of

    root = _store(args, settings)
    bid, d = _one_document_bid(args, root)
    store = ResultStore(Layout(root))
    previous = store.latest(d.doc_id, d.sha256)
    found = store.find(ResultKey(d.doc_id, d.sha256, version_of(VERSION, load_playbook(d.playbook).key)))
    if found is not None and not args.refresh:
        facts, report = rec_list(store.document(found, "facts")), store.document(found, "report")
        _write_out(str(args.out), facts, report if isinstance(report, dict) else {}, report_path=args.report)
        print(f"stored result {found.paths.folder} from {found.created}: {len(facts)} facts. No model call. "
              "Use --refresh to extract again.", file=sys.stderr)
        return 0
    opts = process.Options(cfg=_extract_config(args), model=args.model or settings.model,  # the call log prices the calls at it
                           pictures=_pictures(args, settings))
    saved = asyncio.run(process.Reader(bid, providers.reader(settings, args.model), store, opts=opts).extract(d.no, fresh=True))
    facts, report = rec_list(store.document(saved, "facts")), store.document(saved, "report")
    build(bid)
    _write_out(str(args.out), facts, report if isinstance(report, dict) else {}, report_path=args.report)
    print(_extract_summary(report if isinstance(report, dict) else {}), file=sys.stderr)
    print(f"stored in {saved.paths.folder}, as the bid {bid.bid_id!r} of one document", file=sys.stderr)
    if previous:
        c = diff(rec_list(store.document(previous, "facts")), facts)
        print(f"against {previous.paths.folder}: {c['same']} facts the same, {len(strs(c, 'recoded'))} with another code, "
              f"{c['added']} new, {c['removed']} gone, {c['flags_changed']} with other flags", file=sys.stderr)
    return 0


def _provider_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--provider", choices=PROVIDERS, default=None, help="who serves the model calls (default $FACT_EXTRACTOR_PROVIDER or openai)")


def _extract_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("file")
    p.add_argument("--doc-id", default=None, help="defaults to the file name")
    p.add_argument("--deal-id", required=True)
    p.add_argument("--model", default=None, help="defaults to $FACT_EXTRACTOR_MODEL or the provider's model")
    _provider_arg(p)
    p.add_argument("--votes", type=int, default=3, help="labelling passes per unit; the majority wins")
    p.add_argument("--store", default=None, help="folder results are kept in and looked up from (default: runs)")
    p.add_argument("--refresh", action="store_true", help="extract again even when this file already has a stored result")
    p.add_argument("--no-statements", action="store_true", help="show every fact in the document's own words")
    p.add_argument("--no-xref", action="store_true", help="skip the cross-reference call")
    p.add_argument("--parallel", type=int, default=None, help="calls at once (default 48)")
    p.add_argument("--no-check", action="store_true", help="skip the model contradiction check")
    p.add_argument("--out", default="-", help="facts JSON file, - for stdout")
    p.add_argument("--report", default=None, help="write the run report JSON here")


# --- bid ----------------------------------------------------------------------------------------


def _open_bid(args: argparse.Namespace, settings: Settings) -> Bid | None:
    from .store import Layout

    bid = Bid(Layout(_store(args, settings)), str(args.bid))
    return bid if bid.exists() else None


def _small_client(settings: Settings) -> LLMClient | None:
    return providers.reader(settings) if settings.has_api_key else None


def run_bid_create(args: argparse.Namespace, settings: Settings) -> int:
    from .store import Layout

    print(create_bid(Layout(_store(args, settings)), str(args.name), str(args.deal_id)).bid_id)
    return 0


def _add_one(bid: Bid, args: argparse.Namespace, settings: Settings, *, path: str) -> int:
    data = Path(path).read_bytes()
    doc = asyncio.run(upload.add_file(bid, data, Path(path).name, small=_small_client(settings)))
    fields = {k: v for k, v in (("playbook", args.type), ("issue_number", args.number), ("issue_date", args.date)) if v is not None}
    if args.yes:
        fields["confirmed"] = True
    if fields:
        doc = intake.update_document(bid, doc.no, **fields)
    by = doc.proposed.get("by")
    print(f"{doc.no}  {doc.doc_id}  {doc.playbook}  number {doc.issue_number or '-'}  date {doc.issue_date or '-'}  "
          f"(suggested by {'the model' if by == 'model' else by}: {doc.proposed.get('playbook')})  "
          + ("confirmed" if doc.confirmed else "not confirmed; use --yes"))
    return 0


def run_bid_add(args: argparse.Namespace, settings: Settings) -> int:
    bid = _open_bid(args, settings)
    if bid is None:
        return _fail(f"no bid named {args.bid!r}")
    code = 0
    for path in args.files:
        try:
            _add_one(bid, args, settings, path=str(path))
        except (ValueError, OSError) as e:
            print(f"{path}: {e}", file=sys.stderr)
            code = 1
    return code


def _set_sides(bid: Bid, no: int, sides: list[str]) -> None:
    given = []
    for item in sides:
        name, _, side = item.rpartition("=")
        given.append({"name": name, "side": side})
    doc = intake.update_document(bid, no, speakers=[dict(g) for g in given])
    rest = [{"id": s.id, "side": s.proposed} for s in doc.speakers if not s.side]  # a speaker not named takes the proposed side
    intake.update_document(bid, no, speakers=[dict(r) for r in rest], speakers_confirmed=True)


def run_bid_speakers(args: argparse.Namespace, settings: Settings) -> int:
    bid = _open_bid(args, settings)
    if bid is None:
        return _fail(f"no bid named {args.bid!r}")
    no = int(args.no)
    try:
        doc = bid.document(no)
        if not doc.speakers_confirmed:
            if doc.voices:
                intake.refresh_speakers(bid, no)
            else:
                asyncio.run(upload.suggest(bid, no, _small_client(settings)))
        if args.sides:
            _set_sides(bid, no, list(args.sides))
        doc = bid.document(no)
    except (ValueError, KeyError) as e:
        return _fail(str(e))
    for s in doc.speakers:
        print(f"{s.name}{f' [{s.organisation}]' if s.organisation else ''}: {s.side or '-'} (proposed {s.proposed}, {s.why})")
    print("speakers confirmed" if doc.speakers_confirmed else "not confirmed: give NAME=side for the speakers")
    return 0


def run_bid_show(args: argparse.Namespace, settings: Settings) -> int:
    bid = _open_bid(args, settings)
    if bid is None:
        return _fail(f"no bid named {args.bid!r}")
    m = bid.manifest()
    print(f"{m.name} ({m.bid_id}), deal {m.deal_id}")
    for d in issue_order(m):
        need = intake.ready(d)
        print(f"{d.no:>3}  {d.doc_id}  {d.playbook}  number {d.issue_number or '-'}  date {d.issue_date or '-'}  {d.status}"
              + (f"  needs: {', '.join(need)}" if need and not d.result else ""))
    return 0


def _say(bid: Bid) -> Callable[[StepEvent], None]:
    def say(e: StepEvent) -> None:
        print(f"{'bid' if e.no == 0 else bid.document(e.no).doc_id}: {e.step} {e.status} {e.detail}".rstrip(), file=sys.stderr)

    return say


def _settle_bid(bid: Bid, ledger: Ledger, say: Callable[[StepEvent], None]) -> int:
    """Build the bid from what is stored (no key, nothing waiting), and apply what a later document changed."""
    from .bid import process

    n = len(asyncio.run(process.settle(bid, None, None, say=say)))
    for c in ledger.apply_documents():
        print(f"{c['title']}: the document's value applies (uploaded after the bid team's change)", file=sys.stderr)
    print(f"{n} facts in the bid's list: {bid.paths.facts}")
    return 0


def run_bid_run(args: argparse.Namespace, settings: Settings) -> int:
    """Read every document that is ready (asking RELATE again for the units it left unanswered), then GROUP, the pair check and
    the fact list. With no key and nothing waiting, the bid is built from what is stored."""
    from .api.reading import read_bid
    from .api.services import ProviderModels
    from .bid import process
    from .ledger import Ledger
    from .llm import ModelUnavailable, OpenAIDecisionsClient

    bid = _open_bid(args, settings)
    if bid is None:
        return _fail(f"no bid named {args.bid!r}")
    say = _say(bid)
    waiting = [d for d in bid.manifest().documents if d.confirmed and not d.result]
    ledger = Ledger(bid)
    if not settings.has_api_key and not waiting:
        return _settle_bid(bid, ledger, say)
    opts = process.Options(votes=args.votes, model=args.model or settings.model, on_step=say)
    decisions = OpenAIDecisionsClient(settings.decisions_model) if settings.has_openai_key else None
    try:
        n, failed = asyncio.run(read_bid(bid, ledger, ProviderModels(settings), opts=opts, decisions=decisions))
    except ModelUnavailable as e:
        return _fail(str(e))
    for message in failed:
        print(f"{message}: failed", file=sys.stderr)
    print(f"{n} facts in the bid's list: {bid.paths.facts}")
    return 1 if failed else 0


def _store_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--store", default=None, help="the folder runs and bids are kept in (default: runs)")


def _bid_create_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("name")
    p.add_argument("--deal-id", default="")
    _store_arg(p)


def _bid_add_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("bid")
    p.add_argument("files", nargs="+")
    p.add_argument("--type", default=None, help="the playbook (document type), instead of the proposed one")
    p.add_argument("--number", type=int, default=None, help="issue number, e.g. of an addendum")
    p.add_argument("--date", default=None, help="issue date YYYY-MM-DD")
    p.add_argument("--yes", action="store_true", help="confirm the type, number and date shown")
    _store_arg(p)


def _bid_speakers_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("bid")
    p.add_argument("no", type=int)
    p.add_argument("sides", nargs="*", metavar="NAME=side")
    _store_arg(p)


def _bid_show_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("bid")
    _store_arg(p)


def _bid_run_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("bid")
    p.add_argument("--votes", type=int, default=None, help="labelling passes per unit (default: the playbook's)")
    p.add_argument("--model", default=None, help="defaults to $FACT_EXTRACTOR_MODEL or the provider's model")
    _provider_arg(p)
    _store_arg(p)


# --- cards --------------------------------------------------------------------------------------


def _card_agent(settings: Settings) -> Callable[[Ledger], Agent]:
    """The services a card's turn works with, over any bid's ledger: the chat's own, built from the settings (tests replace this)."""
    from .chat import Agent
    from .chat.judge import planning_from
    from .chat.vectors import vectors_from
    from .ledger import Checker
    from .llm import OpenAIDecisionsClient
    from .chat.holder import ModelHolder

    holder, chat, planning, vectors = ModelHolder(settings=settings), providers.chat(settings), planning_from(settings), vectors_from(settings)
    checker = Checker(OpenAIDecisionsClient(settings.decisions_model)) if settings.has_openai_key else None
    return lambda ledger: Agent(ledger, holder, chat, planning, checker, settings, vectors=vectors)


def run_cards_run(args: argparse.Namespace, settings: Settings) -> int:
    """Write the Overview cards of a bid that have no answer, a failed one or a stale one, here and now (a fresh card is left alone, so
    a second run writes none), one line for each card: its state and cost. `bid run` only reads; this spends tokens on the cards."""
    from .chat.card_runner import CardRunner, log_to_stderr
    from .summaries.card_results import read_all

    from .store import Layout

    store = Path(str(args.runs)) if args.runs else settings.runs_dir
    bid = Bid(Layout(store), str(args.bid))
    if not bid.exists():
        return _fail(f"no bid named {args.bid!r}")
    if not settings.has_api_key:
        return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
    log_to_stderr()
    ledgers: dict[str, Ledger] = {}
    runner = CardRunner(lambda b: ledgers.setdefault(b.bid_id, Ledger(b)), _card_agent(settings), slots=settings.card_slots)

    async def write() -> list[str]:
        queued = runner.queue_after_read(bid)
        await runner.wait_idle()
        return queued

    queued = asyncio.run(write())
    results = read_all(bid)
    for card_id in queued:
        r = results.get(card_id)
        print(f"{card_id}: {'failed: ' + r.error if r is not None and r.error else 'done'}, ${r.cost if r else 0.0:.4f}")
    print(f"{len(queued)} cards written, ${sum(results[i].cost for i in queued if i in results):.4f}")
    return 1 if any(results[i].error for i in queued if i in results) else 0


def _cards_run_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--bid", required=True, help="the bid's ID")
    p.add_argument("--runs", default=None, help="folder that holds the runs (default: runs)")
    _provider_arg(p)


# --- web ----------------------------------------------------------------------------------------


def run_web(args: argparse.Namespace, settings: Settings) -> int:
    import importlib.util

    missing = [m for m in ("fastapi", "uvicorn") if importlib.util.find_spec(m) is None]
    if missing:
        return _fail(f"The web UI needs the web extra ({missing[0]} is missing): uv sync --extra web")
    from .api.serve import serve

    root = Path(str(args.runs)) if args.runs else settings.runs_dir
    export_runs_dir(root)  # the reloading server starts again in a new process and reads it
    print(f"fact-extractor web: http://127.0.0.1:{args.port}  (runs folder: {root})")
    try:
        serve(dataclasses.replace(settings, runs_dir=root), int(args.port), reload=bool(args.reload))
    except KeyboardInterrupt:
        pass
    return 0


def _web_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--runs", default=None, help="folder that holds the runs (default: runs)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--reload", action="store_true", help="development: restart the server when its Python code changes")


# --- eval ---------------------------------------------------------------------------------------


def run_eval_score(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import score as sc

    gold = [item for path in args.gold for item in sc.read_lines(path)]
    result = sc.score(gold, rec_list(json.loads(Path(str(args.facts)).read_text(encoding="utf-8"))))
    print(f"{'code':4} {'gold':>5} {'found':>5} {'recall':>7} {'same code':>9}")
    by_cat = result["by_category"] if isinstance(result["by_category"], dict) else {}
    for c, r in by_cat.items():
        if isinstance(r, dict):
            print(f"{c:4} {r['gold']:5} {r['found']:5} {r['recall']:7} {r['recall_same_code']:9}")
    print(f"all  {result['gold']:5} recall {result['recall']}, under the reference code {result['recall_same_code']}; "
          f"{result['units_used']} units used")
    for m in rec_list(result["missed"])[: int(args.show)]:
        print(f"  - missed {m['category']} {m['text']} [{m['id']}]")
    if args.json:
        Path(str(args.json)).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


def run_eval_bid(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import bid_eval

    bid = _open_bid(args, settings)
    if bid is None:
        return _fail(f"no bid named {args.bid!r} in {_store(args, settings)}")
    try:
        key = json.loads(Path(str(args.key)).read_text(encoding="utf-8"))
        print(bid_eval.report(bid_eval.score(bid, key if isinstance(key, dict) else {})))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return _fail(f"cannot score the bid: {e!r}" if isinstance(e, (KeyError, TypeError)) else f"cannot score the bid: {e}")
    return 0


def run_eval_stability(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import stability

    a = rec_list(json.loads(Path(str(args.a)).read_text(encoding="utf-8")))
    b = rec_list(json.loads(Path(str(args.b)).read_text(encoding="utf-8")))
    r = stability.compare_runs(a, b)
    for label, key in (("facts               ", "facts"), ("cited IDs           ", "cited_ids")):
        a_, b_ = (items(r, key) + [0, 0])[:2]
        print(f"{label}{a_!s:>5} {b_!s:>5}")
    print(f"same codes per ID   {r['same_codes']} of {r['cited_both']}  agreement {r['code_agreement']}")
    print(f"same fact_id        {r['same_fact_id']}  agreement {r['fact_id_agreement']}; ID agreement {r['id_agreement']}")
    for c, row in (r["by_category"].items() if isinstance(r["by_category"], dict) else []):
        if isinstance(row, dict):
            print(f"{c:4} {row['a']:5} {row['b']:5} {row['ids_both']:11}")
    for flip in (r["code_flips"] if isinstance(r["code_flips"], list) else [])[: int(args.show)]:
        print(f"  {flip}")
    if args.json:
        Path(str(args.json)).write_text(json.dumps(r, indent=2), encoding="utf-8")
    return 0


def run_eval_chat(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import chat_eval

    store = _store(args, settings)
    try:
        if args.list:
            lines, unresolved = chat_eval.listing(store, str(args.cases))
            print(lines)
            return 2 if unresolved else 0
        if not settings.has_api_key:
            return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
        out = Path(str(args.out)) if args.out else store / "_chateval" / time.strftime("%Y-%m-%d_%H%M%S")
        only = [x.strip() for x in str(args.only).split(",") if x.strip()] or None
        options = chat_eval.RunOptions(only=only, repeat=int(args.repeat), parallel=int(args.parallel), out=out)
        results = asyncio.run(chat_eval.run(store, str(args.cases), settings, options=options, on_result=_chat_progress))
    except (chat_eval.CaseError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print(chat_eval.report(results))
    print("\n" + chat_eval.timing_report(results))
    print(f"\nResults, report, timing and session logs: {out}")
    return 0


def run_eval_check(args: argparse.Namespace, settings: Settings) -> int:
    """The CHECK call on a stored reading, once; or with --list, its prompt's size and the reading's own Q facts."""
    from .eval import check_eval

    model = args.model or settings.model
    try:
        reading = check_eval.load(Path(str(args.reading)))
        if args.list:
            print(check_eval.listing(reading, model=model))
            return 0
        if not settings.has_api_key:
            return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
        out = asyncio.run(check_eval.run(reading, providers.reader(settings, args.model), model=model))
    except (check_eval.ReadingError, ValueError) as e:
        return _fail(str(e))
    print(out)
    if args.out:
        Path(str(args.out)).write_text(out + "\n", encoding="utf-8")
    return 0


def run_eval_conflicts(args: argparse.Namespace, settings: Settings) -> int:
    """Answer each case's conflict on a copy of the bid through the conflict-decision run, and check what it did (evals/conflicts)."""
    from .eval import conflict_eval

    def progress(r: conflict_eval.Result) -> None:
        print(f"{'pass' if r.passed else 'FAIL'} {r.case} {r.status}, {r.seconds}s", file=sys.stderr)

    store = _store(args, settings)
    try:
        if args.list:
            lines, unresolved = conflict_eval.listing(store, str(args.cases))
            print(lines)
            return 2 if unresolved else 0
        if not settings.has_api_key:
            return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
        out = Path(str(args.out)) if args.out else store / "_conflicteval" / time.strftime("%Y-%m-%d_%H%M%S")
        only = [x.strip() for x in str(args.only).split(",") if x.strip()] or None
        results = asyncio.run(conflict_eval.run(store, str(args.cases), settings, options=conflict_eval.RunOptions(only=only, out=out),
                                                on_result=progress))
    except (conflict_eval.CaseError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print(conflict_eval.report(results))
    print(f"\nResults and report: {out}")
    return 0


def run_eval_policy(args: argparse.Namespace, settings: Settings) -> int:
    """POLICY on made-up statements with a known answer: per (statement, rule) pair, the breaks found, missed and falsely raised."""
    from .eval import policy_eval

    try:
        groups = policy_eval.load(str(args.cases))
        if args.list:
            print(policy_eval.listing(groups))
            return 0
        if not settings.has_api_key:
            return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
        results = asyncio.run(policy_eval.run(groups, providers.reader(settings, args.model)))
    except (policy_eval.CaseError, FileNotFoundError) as e:
        return _fail(str(e))
    print(policy_eval.report(results))
    out = Path(str(args.out)) if args.out else settings.runs_dir / "_policyeval" / time.strftime("%Y-%m-%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(policy_eval.to_json(results), indent=2), encoding="utf-8")
    print(f"\nResults: {out / 'results.json'}")
    return 0


def run_eval_cards(args: argparse.Namespace, settings: Settings) -> int:
    """Write each case's card on a copy of the bid with the card runner, and check what it shows (evals/cards)."""
    from .eval import card_eval

    def progress(r: card_eval.Result) -> None:
        print(f"{'pass' if r.passed else 'FAIL'} {r.case} {r.status}, ${r.cost_usd:.4f}, {r.seconds}s", file=sys.stderr)

    store = _store(args, settings)
    try:
        if args.list:
            lines, unresolved = card_eval.listing(store, str(args.cases))
            print(lines)
            return 2 if unresolved else 0
        if not settings.has_api_key:
            return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
        out = Path(str(args.out)) if args.out else store / "_cardeval" / time.strftime("%Y-%m-%d_%H%M%S")
        only = [x.strip() for x in str(args.only).split(",") if x.strip()] or None
        results = asyncio.run(card_eval.run(store, str(args.cases), settings, options=card_eval.RunOptions(only=only, out=out),
                                            on_result=progress))
    except (card_eval.CaseError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print(card_eval.report(results))
    print(f"\nResults and report: {out}")
    return 0


def run_eval_home(args: argparse.Namespace, settings: Settings) -> int:
    """Ask each case's message to the Bids-page chat over a copy of the bids, and check the reply (evals/home)."""
    from .eval import home_eval

    def progress(r: home_eval.Result) -> None:
        print(f"{'pass' if r.passed else 'FAIL'} {r.case}, {r.seconds}s", file=sys.stderr)

    store = _store(args, settings)
    try:
        if args.list:
            lines, unresolved = home_eval.listing(store, str(args.cases))
            print(lines)
            return 2 if unresolved else 0
        if not settings.has_api_key:
            return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
        out = Path(str(args.out)) if args.out else store / "_homeeval" / time.strftime("%Y-%m-%d_%H%M%S")
        only = [x.strip() for x in str(args.only).split(",") if x.strip()] or None
        results = asyncio.run(home_eval.run(store, str(args.cases), settings, options=home_eval.RunOptions(only=only, out=out),
                                            on_result=progress))
    except (home_eval.CaseError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print(home_eval.report(results))
    print(f"\nResults and report: {out}")
    return 0


def run_eval_search(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import search_eval
    from .llm import OpenAIEmbedder

    embedder = OpenAIEmbedder(settings.embed_model) if settings.has_openai_key and settings.embed_model else None
    options = search_eval.Options(weight=float(args.weight), top=int(args.top))
    try:
        report = asyncio.run(search_eval.run(_store(args, settings), str(args.gold), embedder, options=options))
    except (search_eval.CaseError, search_eval.EmbedError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print(search_eval.report_text(report))
    if args.json:
        Path(str(args.json)).write_text(json.dumps(search_eval.as_json(report), indent=2), encoding="utf-8")
    return 0


def run_eval_matrix(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import matrix_score as ms

    try:
        print(ms.run(_store(args, settings), str(args.bid), str(args.reference)), end="")
    except (ms.ReferenceFileError, FileNotFoundError) as e:
        return _fail(str(e))
    return 0


def run_eval_outline(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import outline_score as oscore

    if bool(args.record) == bool(args.bid):
        return _fail("give one of --record FILE or --bid ID")
    try:
        record = oscore.load_record_file(Path(str(args.record))) if args.record else oscore.stored_record(_store(args, settings), str(args.bid))
        print(oscore.report_text(oscore.run(Path(str(args.key)), record)), end="")
    except (oscore.KeyFileError, oscore.RecordError, FileNotFoundError) as e:
        return _fail(str(e))
    return 0


def _chat_progress(r: Result) -> None:
    print(f"{'pass' if r.passed else 'FAIL'} {r.case} {r.messages} messages, {r.seconds}s", file=sys.stderr)


# --- eval: the unit label set -------------------------------------------------------------------


def _label_error(e: Exception) -> int:
    return _fail(f"labels: {e}")


def _playbook(args: argparse.Namespace) -> Playbook:
    return load_playbook(str(args.playbook))


def run_eval_label_sample(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import label_file, label_run, score as sc

    out = Path(str(args.out))
    if out.exists() and not args.force:
        return _fail(f"{out} exists and may hold a person's labels; pass --force to replace it")
    items = [item for path in args.gold for item in sc.read_lines(path)]
    source = Path(str(args.file))
    file = label_run.sample_file(_tagged(args), items, source=source, playbook=str(args.playbook), n=int(args.n), seed=int(args.seed))
    label_file.write(out, file)
    given = sum(bool(r.reference) for r in file.rows)
    print(f"{len(file.rows)} units of {file.meta['units_in_document']} written to {out}; {given} have a reference label")
    return 0


def run_eval_label_annotate(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import annotate, label_file, label_run
    from .llm import CallLog, Logged, purpose_of

    if not settings.has_api_key:
        return _fail(f"{settings.api_key_name} is not set (put it in .env or the environment)")
    model = str(args.model or settings.annotator_model or settings.model)
    path, source, pb = Path(str(args.labels)), Path(str(args.file)), _playbook(args)
    try:
        file, doc = label_file.read(path), _tagged(args)
        label_run.check_source(file, doc, source)
        log = CallLog()
        client = Logged(providers.reader(settings, model), log, model=model, purpose=purpose_of)
        done, left = asyncio.run(label_run.annotate_file(file, annotate.Annotator(doc, pb, client)))
    except (label_file.LabelFileError, OSError) as e:
        return _label_error(e)
    done.meta.update({"annotator": model, "annotator_effort": annotate.EFFORT, "annotator_prompt": annotate.annotate_prompt(pb),
                      "annotator_cost_usd": f"{log.total_cost():.4f}"})
    label_file.write(path, done)
    print(f"{len(done.rows) - left} of {len(done.rows)} units labelled by {model} (effort {annotate.EFFORT}); "
          f"{sum(bool(r.unsure) for r in done.rows)} unsure; about ${log.total_cost():.4f}")
    return 0


def _predictions(args: argparse.Namespace) -> list[dict[str, Prediction]]:
    from .eval import label_run

    return [label_run.load_predictions(p, _playbook(args)) for p in args.result or []]


def run_eval_labels(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import label_file, label_score

    try:
        rows = label_file.read(str(args.labels)).rows
        runs = _predictions(args)
    except (label_file.LabelFileError, OSError) as e:
        return _label_error(e)
    for path, preds in zip(args.result, runs):
        scored = label_score.score(rows, preds)
        print(f"== {path}\n{label_score.report(scored)}\n")
        if args.json:
            Path(f"{args.json}.{Path(path).parent.name}.json" if len(runs) > 1 else str(args.json)).write_text(
                json.dumps(label_score.as_json(scored), indent=2), encoding="utf-8")
    return 0


def run_eval_label_review(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import label_file, label_review

    try:
        file = label_file.read(str(args.labels))
        runs = _predictions(args)
    except (label_file.LabelFileError, OSError) as e:
        return _label_error(e)
    rows = label_review.sheet_rows(file, runs)
    shown = runs[0] if args.show_extractor and runs else None
    Path(str(args.out)).write_text(label_review.write_sheet(rows, file.meta, shown), encoding="utf-8")
    print(f"{len(rows)} of {len(file.rows)} units need a person; fill the `human` column of {args.out} "
          f"(a code, - for no point, = for a continuation), then: fact-extractor eval label-merge {args.labels} {args.out}")
    return 0


def run_eval_label_merge(args: argparse.Namespace, settings: Settings) -> int:
    from .eval import label_file, label_review

    try:
        file = label_file.read(str(args.labels))
        sheet = label_review.read_sheet(Path(str(args.sheet)).read_text(encoding="utf-8"))
        merged, n = label_file.merge(file, sheet, _playbook_codes(args))
    except (label_file.LabelFileError, OSError) as e:
        return _label_error(e)
    label_file.write(str(args.labels), merged)
    print(f"{n} rows got a human label; {sum(not r.human for r in merged.rows)} of {len(merged.rows)} are still unreviewed")
    return 0


def _playbook_codes(args: argparse.Namespace) -> tuple[str, ...]:
    from .eval import annotate

    return annotate.codes_of(_playbook(args))


def _eval_score_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("gold", nargs="+", help="reference files, one CODE|fact|IDs|flags line per fact")
    p.add_argument("--facts", required=True, help="facts JSON of a run")
    p.add_argument("--show", type=int, default=10, help="misses to list")
    p.add_argument("--json", default=None, help="write the full score here")


def _eval_bid_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("bid")
    p.add_argument("key", help="the key file, JSON")
    _store_arg(p)


def _eval_stability_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("a", help="facts JSON of one run")
    p.add_argument("b", help="facts JSON of another run")
    p.add_argument("--show", type=int, default=10, help="code differences to list")
    p.add_argument("--json", default=None, help="write the numbers here")


def _eval_chat_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("cases", help="the cases file, YAML (evals/chat/<bid>.yaml)")
    _store_arg(p)
    p.add_argument("--only", default="", help="only these case IDs or kinds, comma separated")
    p.add_argument("--repeat", type=int, default=1, help="run each case this many times")
    p.add_argument("--parallel", type=int, default=4, help="conversations at once")
    p.add_argument("--out", default=None, help="folder for results.json, report.txt and the session logs")
    p.add_argument("--list", action="store_true", help="show the cases and the facts they name; no model call")


def _eval_check_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("reading", help="a stored reading's folder (runs/_docs/<doc>/res_*: units.json, facts.json, meta.json)")
    p.add_argument("--model", default=None, help="defaults to $FACT_EXTRACTOR_MODEL or the provider's model")
    _provider_arg(p)
    p.add_argument("--list", action="store_true", help="show the prompt's size and the reading's Q facts; no model call")
    p.add_argument("--out", default=None, help="also write the report here")


def _eval_conflicts_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("cases", help="the cases file, YAML (evals/conflicts/<bid>.yaml)")
    _store_arg(p)
    p.add_argument("--only", default="", help="only these case IDs or kinds, comma separated")
    p.add_argument("--out", default=None, help="folder for results.json and report.txt")
    p.add_argument("--list", action="store_true", help="show the cases and check what they name against the bid; no model call")


def _eval_policy_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("cases", help="the cases file, YAML (evals/policy/cases.yaml)")
    p.add_argument("--model", default=None, help="defaults to $FACT_EXTRACTOR_MODEL or the provider's model")
    _provider_arg(p)
    p.add_argument("--list", action="store_true", help="check the cases file and show the task text each call would send; no model call")
    p.add_argument("--out", default=None, help="folder for results.json (default: <runs>/_policyeval/<time>)")


def _eval_cards_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("cases", help="the cases file, YAML (evals/cards/<bid>.yaml)")
    _store_arg(p)
    p.add_argument("--only", default="", help="only these case IDs or kinds, comma separated")
    p.add_argument("--out", default=None, help="folder for results.json and report.txt")
    p.add_argument("--list", action="store_true", help="show the cases and check the facts they name against the bid; no model call")


def _eval_home_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("cases", help="the cases file, YAML (evals/home/<store>.yaml)")
    _store_arg(p)
    p.add_argument("--only", default="", help="only these case IDs or kinds, comma separated")
    p.add_argument("--out", default=None, help="folder for results.json and report.txt")
    p.add_argument("--list", action="store_true", help="show the cases and check that the store has their bids; no model call")


def _eval_search_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("gold", help="the gold file, YAML (evals/search/<bid>.yaml)")
    _store_arg(p)
    p.add_argument("--weight", type=float, default=2.0, help="what a rank by meaning counts against a word rank in `rich`")
    p.add_argument("--top", type=int, default=30, help="facts by meaning per question in `rich`")
    p.add_argument("--json", default=None, help="write the ranks and numbers here")


def _eval_matrix_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("bid")
    p.add_argument("reference", help="the reference set, JSON (evals/matrix/<bid>.json)")
    _store_arg(p)


def _eval_outline_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("key", help="the answer key, YAML (evals/outline/<bid>.yaml)")
    p.add_argument("--record", default=None, help="a stored outline record, JSON (chat/outlines/<id>.json)")
    p.add_argument("--bid", default=None, help="score the bid's latest stored outline instead of a record file")
    _store_arg(p)


def _labels_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("labels", help="the label file, TSV (evals/labels/NAME.tsv)")
    p.add_argument("--playbook", default="rfp", help="the playbook whose categories apply (default rfp)")


def _result_arg(p: argparse.ArgumentParser, *, required: bool) -> None:
    p.add_argument("--result", action="append", required=required, metavar="PATH",
                   help="a stored result's labels.json, or its folder; repeat for several runs")


def _eval_label_sample_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("file", help="the document the units are drawn from")
    p.add_argument("--gold", nargs="+", required=True, help="reference lists whose codes fill `reference`")
    p.add_argument("--out", required=True, help="the label file to write")
    p.add_argument("--n", type=int, default=150, help="units to draw (default 150)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--playbook", default="rfp")
    p.add_argument("--doc-id", default=None, help="defaults to the file name")
    p.add_argument("--force", action="store_true", help="replace an existing label file")


def _eval_label_annotate_args(p: argparse.ArgumentParser) -> None:
    _labels_arg(p)
    p.add_argument("file", help="the document the label file was drawn from")
    p.add_argument("--model", default=None, help="the annotator; default $FACT_EXTRACTOR_ANNOTATOR_MODEL, else the extraction model")
    _provider_arg(p)
    p.add_argument("--doc-id", default=None, help="defaults to the file name")


def _eval_labels_args(p: argparse.ArgumentParser) -> None:
    _labels_arg(p)
    _result_arg(p, required=True)
    p.add_argument("--json", default=None, help="write the figures here (one file per run when there are several)")


def _eval_label_review_args(p: argparse.ArgumentParser) -> None:
    _labels_arg(p)
    _result_arg(p, required=False)
    p.add_argument("--out", required=True, help="the review sheet to write")
    p.add_argument("--show-extractor", action="store_true", help="show the first run's label in the sheet (it pulls a reviewer towards it)")


def _eval_label_merge_args(p: argparse.ArgumentParser) -> None:
    _labels_arg(p)
    p.add_argument("sheet", help="the filled review sheet")


# --- the tables ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Command:
    name: str
    help: str
    setup: Setup
    run: Run


def _file_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("file")
    p.add_argument("--doc-id", default=None, help="defaults to the file name")


BID_COMMANDS = (
    Command("create", "start an empty bid", _bid_create_args, run_bid_create),
    Command("add", "add files to a bid and show what each looks like", _bid_add_args, run_bid_add),
    Command("speakers", "show or set who is on which side in a call; NAME=buyer|ours|other|unknown", _bid_speakers_args, run_bid_speakers),
    Command("show", "the documents of a bid, in issue order, and what each still needs", _bid_show_args, run_bid_show),
    Command("run", "read every document that is ready, then build the bid's fact list", _bid_run_args, run_bid_run),
)
EVAL_COMMANDS = (
    Command("score", "score a run against a reference list by source ID (no model call)", _eval_score_args, run_eval_score),
    Command("bid", "score a built bid against a key of relations, sides and groups (no model call)", _eval_bid_args, run_eval_bid),
    Command("chat", "run chat cases against a bid (spends API tokens unless --list)", _eval_chat_args, run_eval_chat),
    Command("conflicts", "answer conflicts through the decision run on a copy of a bid and check the result (spends API tokens unless --list)",
            _eval_conflicts_args, run_eval_conflicts),
    Command("policy", "ask POLICY on made-up statements with a known answer and score the breaks (spends API tokens unless --list)",
            _eval_policy_args, run_eval_policy),
    Command("cards", "write Overview cards on a copy of a bid and check them (spends API tokens unless --list)",
            _eval_cards_args, run_eval_cards),
    Command("home", "ask the Bids-page chat questions over a copy of a store's bids and check the replies (spends API tokens unless --list)",
            _eval_home_args, run_eval_home),
    Command("search", "where the facts a question needs land in the chat's search, by variant (embeds only with a key)",
            _eval_search_args, run_eval_search),
    Command("matrix", "score a bid's stored matrix against a reference set (no model call)", _eval_matrix_args, run_eval_matrix),
    Command("outline", "score a stored response outline against an answer key (no model call)", _eval_outline_args, run_eval_outline),
    Command("stability", "how far two runs on the same document agree", _eval_stability_args, run_eval_stability),
    Command("check", "ask the CHECK call once on a stored reading and show its sides beside the reading's (spends API tokens unless --list)",
            _eval_check_args, run_eval_check),
    Command("label-sample", "draw the units to label, at random over all units, and fill `reference` (no model call)",
            _eval_label_sample_args, run_eval_label_sample),
    Command("label-annotate", "a second model labels the sampled units (spends API tokens)", _eval_label_annotate_args, run_eval_label_annotate),
    Command("labels", "precision and recall of a run's unit labels against a label file (no model call)", _eval_labels_args, run_eval_labels),
    Command("label-review", "write the rows of a label file a person must decide", _eval_label_review_args, run_eval_label_review),
    Command("label-merge", "put a filled review sheet back into the label file", _eval_label_merge_args, run_eval_label_merge),
)
COMMANDS = (
    Command("tag", "print the tagged text sent to the model", _file_args, run_tag),
    Command("anchors", "print the anchor map as JSON lines", _file_args, run_anchors),
    Command("extract", "extract the facts of one file as a bid of one document, or show the stored result",
            _extract_args, run_extract),
    Command("web", "open the chat workspace in a browser (needs the web extra)", _web_args, run_web),
)
CARDS_COMMANDS = (
    Command("run", "write the Overview cards that have no answer or a stale one (spends API tokens)", _cards_run_args, run_cards_run),
)
GROUPS = (("bid", "a bid: several documents about one opportunity, read one by one and listed together", BID_COMMANDS),
          ("cards", "the Overview's cards of a bid, written by the chat's own turn", CARDS_COMMANDS),
          ("eval", "score runs, bids and chat cases; measure the unit labels", EVAL_COMMANDS))


def _add(sub: argparse._SubParsersAction[argparse.ArgumentParser], c: Command) -> None:
    p = sub.add_parser(c.name, help=c.help)
    c.setup(p)
    p.set_defaults(run=c.run)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="fact-extractor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in COMMANDS:
        _add(sub, c)
    for name, help_, commands in GROUPS:
        group = sub.add_parser(name, help=help_).add_subparsers(dest=f"{name}_cmd", required=True)
        for c in commands:
            _add(group, c)
    return ap


def main(argv: list[str] | None = None) -> int:
    load_env()
    args = build_parser().parse_args(argv)
    run = args.run
    settings = Settings.load()
    provider = getattr(args, "provider", None)
    if provider:
        try:
            settings = settings.with_provider(provider)
        except ValueError as e:
            return _fail(str(e))
    return int(run(args, settings))


if __name__ == "__main__":
    raise SystemExit(main())
