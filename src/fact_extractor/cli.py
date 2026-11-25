"""Command line: tag a PDF, extract and store its facts, score a run, build a reference list, open the web workspace."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict

from .pdf import read_pdf
from .settings import apply_dotenv
from .tagging import tag_pages


def load_env(path: str = ".env") -> None:
    """Read KEY=value lines from `path` into the environment, without overriding what is already set."""
    apply_dotenv(path)


def main(argv: list[str] | None = None) -> int:
    load_env()
    ap = argparse.ArgumentParser(prog="fact-extractor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in (
        ("tag", "print the tagged text sent to the model"),
        ("anchors", "print the anchor map as JSON lines"),
        ("extract", "extract the facts of one file as a bid of one document, or show the stored result (needs OPENAI_API_KEY to extract)"),
    ):
        p = sub.add_parser(name, help=help_)
        p.add_argument("pdf")
        p.add_argument("--doc-id", default=None, help="defaults to the file name")
        if name == "extract":
            p.add_argument("--deal-id", required=True)
            p.add_argument("--model", default=None, help="defaults to $FACT_EXTRACTOR_MODEL or gpt-6-luna")
            p.add_argument("--votes", type=int, default=3, help="labelling passes per unit; the majority wins")
            p.add_argument("--store", default="runs", help="folder results are kept in and looked up from")
            p.add_argument(
                "--refresh", action="store_true",
                help="extract again even when this PDF already has a stored result, and say what changed",
            )
            p.add_argument("--no-statements", action="store_true", help="show every fact in the RFP's own words")
            p.add_argument("--no-xref", action="store_true", help="skip the cross-reference call (references are found by the model and verified in code)")
            p.add_argument("--parallel", type=int, default=None, help="calls at once (default 48)")
            p.add_argument("--no-check", action="store_true", help="skip the model contradiction check")
            p.add_argument("--out", default="-", help="facts JSON file, - for stdout")
            p.add_argument("--report", default=None, help="write the run report JSON here")
    sc = sub.add_parser("score", help="score a run against a reference list by source ID (no model call)")
    sc.add_argument("gold", nargs="+", help="reference files, one CODE|fact|IDs|flags line per fact")
    sc.add_argument("--facts", required=True, help="facts JSON written by extract")
    sc.add_argument("--show", type=int, default=10, help="misses to list")
    sc.add_argument("--json", default=None, help="write the full score here")
    st = sub.add_parser("stability", help="how far two runs on the same document agree")
    st.add_argument("a", help="facts JSON of one run")
    st.add_argument("b", help="facts JSON of another run")
    st.add_argument("--show", type=int, default=10, help="code differences to list")
    st.add_argument("--json", default=None, help="write the numbers here")
    g = sub.add_parser("golden", help="build a reference (gold) fact list from a PDF with the golden-dataset builder (needs the evals extra and OPENAI_API_KEY)")
    g.add_argument("pdf")
    g.add_argument("--doc-id", default=None, help="defaults to the file name")
    g.add_argument("--out", default=None, help="folder for the run; defaults to runs/<doc id>/golden")
    g.add_argument("--codes", default="BCGXDSER", help="categories to build, a subset of BCGXDSER (Q is not supported)")
    g.add_argument("--cases", type=int, default=30, help="checked cases to aim for per category")
    g.add_argument("--config", default="goldset.yaml", help="goldset settings; case budgets are raised to fit --cases")
    web = sub.add_parser("web", help="open the chat workspace (corrections, summaries) in a browser (needs the web extra)")
    web.add_argument("--runs", default="runs", help="folder that holds the runs (default: runs)")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--reload", action="store_true", help="development: restart the server when its Python code changes")
    ce = sub.add_parser("chat-eval", help="run chat cases against a bid in each plan mode and compare them (spends API tokens unless --list)")
    ce.add_argument("cases", help="the cases file, YAML (evals/chat/durham.yaml)")
    ce.add_argument("--store", default="runs", help="the folder runs and bids are kept in")
    ce.add_argument("--modes", default="plan",
                    help="plan modes to run, comma separated: plan (a plan waits when it changes a record, several facts or a "
                         "conflict), plan-never, plan-always")
    ce.add_argument("--only", default="", help="only these case IDs or kinds, comma separated")
    ce.add_argument("--repeat", type=int, default=1, help="run each case this many times per mode")
    ce.add_argument("--parallel", type=int, default=4, help="conversations at once")
    ce.add_argument("--out", default=None, help="folder for results.json, report.txt and the session logs; defaults to runs/_chateval/<time>")
    ce.add_argument("--list", action="store_true", help="show the cases and the facts they name; no model call")
    bd = sub.add_parser("bid", help="a bid: several documents about one opportunity, read one by one and listed together")
    bsub = bd.add_subparsers(dest="bid_cmd", required=True)
    b = bsub.add_parser("create", help="start an empty bid")
    b.add_argument("name")
    b.add_argument("--deal-id", default="")
    b = bsub.add_parser("add", help="add files to a bid and show what each looks like")
    b.add_argument("bid")
    b.add_argument("files", nargs="+")
    b.add_argument("--type", default=None, help="the playbook (document type), instead of the proposed one")
    b.add_argument("--number", type=int, default=None, help="issue number, e.g. of an addendum")
    b.add_argument("--date", default=None, help="issue date YYYY-MM-DD")
    b.add_argument("--yes", action="store_true", help="confirm the type, number and date shown")
    b = bsub.add_parser("speakers", help="show or set who is on which side in a call; NAME=buyer|ours|other|unknown")
    b.add_argument("bid")
    b.add_argument("no", type=int)
    b.add_argument("sides", nargs="*", metavar="NAME=side")
    b = bsub.add_parser("run", help="extract every document that is ready, then build the bid's fact list")
    b.add_argument("bid")
    b.add_argument("--votes", type=int, default=None, help="labelling passes per unit (default: the playbook's)")
    b.add_argument("--model", default=None, help="defaults to $FACT_EXTRACTOR_MODEL or gpt-6-luna")
    b = bsub.add_parser("show", help="the documents of a bid, in issue order, and what each still needs")
    b.add_argument("bid")
    b = bsub.add_parser("eval", help="score a built bid against a key of relations, sides and groups (no model call)")
    b.add_argument("bid")
    b.add_argument("key", help="the key file, JSON")
    for b in bsub.choices.values():
        b.add_argument("--store", default="runs", help="the folder runs and bids are kept in")
    args = ap.parse_args(argv)

    if args.cmd == "bid":
        return _bid(args)
    if args.cmd == "chat-eval":
        return _chat_eval(args)
    if args.cmd == "web":
        return _web(args)
    if args.cmd == "golden":
        return _golden(args)
    if args.cmd == "score":
        return _score(args)
    if args.cmd == "stability":
        return _stability(args)

    if args.cmd == "extract":
        return _extract(args)
    doc_id = args.doc_id or args.pdf.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    doc = tag_pages(doc_id, read_pdf(args.pdf))
    if args.cmd == "tag":
        sys.stdout.write(doc.tagged_text)
    else:
        for a in doc.anchors.values():
            print(json.dumps(asdict(a)))
    return 0


def _write_out(args, facts: list[dict], report: dict) -> None:
    text = json.dumps(facts, indent=2)
    if args.out == "-":
        print(text)
    else:
        with open(args.out, "w") as f:
            f.write(text)
    if args.report:
        with open(args.report, "w") as f:
            json.dump(report, f, indent=2)


def _one_document_bid(args, doc_id: str):
    """The bid of one document that `extract FILE` makes (a single RFP is a bid with one document): its ID is the document's
    slug, and a second `extract` of the same file finds the same bid."""
    from pathlib import Path

    from .bid import intake
    from .bid.manifest import Bid, create_bid, slug
    from .store import Layout

    layout, data = Layout(Path(args.store)), Path(args.pdf).read_bytes()
    existing = Bid(layout, slug(doc_id))
    if existing.exists() and any(d.doc_id == doc_id for d in existing.manifest().documents):
        return existing, next(d for d in existing.manifest().documents if d.doc_id == doc_id)
    bid = create_bid(layout, doc_id, args.deal_id)
    d = intake.add_document(bid, data, os.path.basename(args.pdf))
    d = intake.update_document(bid, d.no, doc_id=doc_id, playbook="rfp", confirmed=True)
    return bid, d


def _extract(args) -> int:
    """`extract FILE`: read one file as a bid of one document, store the result, and build the bid's fact list."""
    import dataclasses
    from pathlib import Path

    from .bid import process
    from .bid.build import build
    from .extract import VERSION, Config
    from .llm import OpenAIClient
    from .stability import diff
    from .store import Layout, ResultKey, ResultStore, version_of

    doc_id = args.doc_id or args.pdf.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    bid, d = _one_document_bid(args, doc_id)
    store = ResultStore(Layout(Path(args.store)))
    previous = store.latest(d.doc_id, d.sha256)
    found = store.find(ResultKey(d.doc_id, d.sha256, version_of(VERSION, "rfp@1")))
    if found is not None and not args.refresh:
        _write_out(args, store.document(found, "facts"), store.document(found, "report"))
        print(f"stored result {found.paths.folder} from {found.created}: {len(store.document(found, 'facts'))} facts. "
              "No model call. Use --refresh to extract again.", file=sys.stderr)
        return 0
    cfg = Config(votes=args.votes, statements=not args.no_statements, check=not args.no_check, xref=not args.no_xref)
    if args.parallel:
        cfg = dataclasses.replace(cfg, max_parallel=args.parallel)
    reader = process.Reader(bid, OpenAIClient(args.model), store, opts=process.Options(cfg=cfg))
    saved = asyncio.run(reader.extract(d.no, fresh=True))
    facts, report = store.document(saved, "facts"), store.document(saved, "report")
    build(bid)
    _write_out(args, facts, report)
    r = report
    print(
        f"{r['facts']} facts from {r['ids']} units in {r['seconds']['total']} s: "
        f"{r['facts_votes_agreed']} with all {r['votes']} votes agreed, {r['facts_votes_split']} split; "
        f"{r['output_tokens']} output tokens, cache hit {r['cache_hit_calls_2_to_n']}, "
        f"failed calls {r['failed_calls']}, cut calls {r['cut_calls']}, incomplete calls {r['incomplete_calls']}, "
        f"{len(r['retried_calls'])} retried",
        file=sys.stderr,
    )
    print(f"stored in {saved.paths.folder}, as the bid {bid.bid_id!r} of one document", file=sys.stderr)
    if previous:
        c = diff(store.document(previous, "facts"), facts)
        print(
            f"against {previous.paths.folder}: {c['same']} facts the same, {len(c['recoded'])} with another code, "
            f"{c['added']} new, {c['removed']} gone, {c['flags_changed']} with other flags",
            file=sys.stderr,
        )
    return 0


def _score(args) -> int:
    from . import score as sc

    gold = [item for path in args.gold for item in sc.read_lines(path)]
    with open(args.facts) as f:
        result = sc.score(gold, json.load(f))
    print(f"{'code':4} {'gold':>5} {'found':>5} {'recall':>7} {'same code':>9}")
    for c, r in result["by_category"].items():
        print(f"{c:4} {r['gold']:5} {r['found']:5} {r['recall']:7} {r['recall_same_code']:9}")
    print(f"all  {result['gold']:5} recall {result['recall']}, under the reference code {result['recall_same_code']}; "
          f"{result['units_used']} units used")
    for m in result["missed"][: args.show]:
        print(f"  - missed {m['category']} {m['text']} [{m['id']}]")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result, f, indent=2)
    return 0


def _chat_eval(args) -> int:
    import asyncio
    import time

    from . import chateval

    try:
        if args.list:
            print(chateval.listing(args.store, args.cases))
            return 0
        if not os.environ.get("OPENAI_API_KEY"):
            print("OPENAI_API_KEY is not set (put it in .env or the environment)", file=sys.stderr)
            return 1
        modes = tuple(m.strip() for m in args.modes.split(",") if m.strip())
        if bad := [m for m in modes if m not in chateval.MODES]:
            print(f"unknown mode {bad[0]}; modes: {', '.join(chateval.MODES)}", file=sys.stderr)
            return 2
        out = args.out or os.path.join(args.store, "_chateval", time.strftime("%Y-%m-%d_%H%M%S"))
        results = asyncio.run(chateval.run(
            args.store, args.cases, modes, [x.strip() for x in args.only.split(",") if x.strip()] or None,
            args.repeat, args.parallel, out,
            on_result=lambda r: print(f"{'pass' if r.passed else 'FAIL'} {r.case} [{r.mode}] {r.messages} messages, {r.seconds}s",
                                      file=sys.stderr)))
    except (chateval.CaseError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 2
    print(chateval.report(results))
    print(f"\nResults, report and session logs: {out}")
    return 0


def _golden(args) -> int:
    from . import golden
    from .store import safe_name

    if (missing := golden.missing_dependency()) is not None:
        print(f"The golden-dataset builder needs the evals extra ({missing} is missing): uv sync --extra evals", file=sys.stderr)
        return 1
    if not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is not set (put it in .env or the environment)", file=sys.stderr)
        return 1
    codes = args.codes.upper()
    if not codes or any(c not in golden.CODES for c in codes):
        print(f"--codes takes letters from {golden.CODES}; Q (contradictions) is not supported", file=sys.stderr)
        return 2
    doc_id = args.doc_id or args.pdf.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    out = args.out or os.path.join("runs", safe_name(doc_id), "golden")
    r = golden.build(args.pdf, out, codes, args.cases, args.config, log=lambda m: print(m, file=sys.stderr), doc_id=doc_id)
    print(f"{r['accepted']} reference facts in {r['gold']}: " + ", ".join(f"{c} {n}" for c, n in r["by_code"].items()))
    print("This is a checked sample of the RFP's facts, not every fact: a score against it is recall on the sample.")
    print("goldset coverage (share of the document's sections a checked case touches): "
          + ", ".join(f"{c} {v:.0%}" for c, v in r["coverage"].items()))
    print(f"{r['rejected']} lines refused ({r['rejected_file']}), {r['needs_human']} cases need a human; report: {r['report']}")
    print(f"Next: fact-extractor score {r['gold']} --facts <facts.json>")
    return 0


def _web(args) -> int:
    import importlib.util

    missing = [m for m in ("fastapi", "uvicorn") if importlib.util.find_spec(m) is None]
    if missing:
        print(f"The web UI needs the web extra ({missing[0]} is missing): uv sync --extra web", file=sys.stderr)
        return 1
    from .web.server import serve

    try:
        serve(args.runs, args.port, reload=args.reload)
    except KeyboardInterrupt:
        pass
    return 0


def _suggest_speakers(bid, doc):
    """For a call with unconfirmed speakers, when a key is set: ask the model who speaks each line (once), then who is on
    which side. Any failure leaves what was there."""
    from . import playbooks
    from .bid import process
    from .web import has_api_key

    if doc.speakers_confirmed or not playbooks.load(doc.playbook).spoken or not has_api_key():
        return doc
    try:
        from .llm import OpenAIClient

        client = OpenAIClient()
        if not doc.voices:
            doc = asyncio.run(process.read_voices(bid, doc.no, client)) or doc
        if doc.speakers:
            doc = asyncio.run(process.suggest_speakers(bid, doc.no, client)) or doc
    except Exception:
        pass
    return doc


def _bid_add(args, bid) -> int:
    from .bid import intake

    code = 0
    for path in args.files:
        try:
            with open(path, "rb") as f:
                doc = intake.add_document(bid, f.read(), os.path.basename(path))
            fields = {k: v for k, v in (("playbook", args.type), ("issue_number", args.number), ("issue_date", args.date)) if v is not None}
            if args.yes:
                fields["confirmed"] = True
            if fields:
                doc = intake.update_document(bid, doc.no, **fields)
            doc = _suggest_speakers(bid, doc)
        except (ValueError, OSError) as e:
            print(f"{path}: {e}", file=sys.stderr)
            code = 1
            continue
        by = doc.proposed.get("by")
        print(
            f"{doc.no}  {doc.doc_id}  {doc.playbook}  number {doc.issue_number or '-'}  date {doc.issue_date or '-'}  "
            f"(suggested by {'the model' if by == 'model' else by}: {doc.proposed.get('playbook')})  "
            + ("confirmed" if doc.confirmed else "not confirmed; use --yes")
        )
    return code


def _bid_speakers(args, bid) -> int:
    from .bid import intake

    try:
        doc = bid.document(args.no)
        if not doc.speakers_confirmed:
            doc = _suggest_speakers(bid, doc) if not doc.voices else intake.refresh_speakers(bid, args.no)
        if args.sides:
            given = []
            for item in args.sides:
                name, _, side = item.rpartition("=")
                given.append({"name": name, "side": side})
            doc = intake.update_document(bid, args.no, speakers=given)
            # a speaker not named takes the proposed side; the sides are then confirmed
            rest = [{"id": s.id, "side": s.proposed} for s in doc.speakers if not s.side]
            doc = intake.update_document(bid, args.no, speakers=rest, speakers_confirmed=True)
    except (ValueError, KeyError) as e:
        print(e, file=sys.stderr)
        return 1
    for s in doc.speakers:
        org = f" [{s.organisation}]" if s.organisation else ""
        print(f"{s.name}{org}: {s.side or '-'} (proposed {s.proposed}, {s.why})")
    print("speakers confirmed" if doc.speakers_confirmed else "not confirmed: give NAME=side for the speakers")
    return 0


def _bid_eval(args, bid) -> int:
    from . import bideval

    try:
        with open(args.key, encoding="utf-8") as f:
            key = json.load(f)
        print(bideval.report(bideval.score(bid, key)))
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"cannot score the bid: {e!r}" if isinstance(e, (KeyError, TypeError)) else f"cannot score the bid: {e}", file=sys.stderr)
        return 1
    return 0


def _bid_show(bid) -> int:
    from .bid import intake
    from .bid.order import issue_order

    m = bid.manifest()
    print(f"{m.name} ({m.bid_id}), deal {m.deal_id}")
    for d in issue_order(m):
        need = intake.ready(d)
        print(
            f"{d.no:>3}  {d.doc_id}  {d.playbook}  number {d.issue_number or '-'}  date {d.issue_date or '-'}  "
            f"{d.status}" + (f"  needs: {', '.join(need)}" if need and not d.result else "")
        )
    return 0


def _bid_run(args, bid) -> int:
    """`bid run`: read every document that is ready (asking RELATE again for the units it left unanswered), then GROUP,
    the pair check and the fact list."""
    from pathlib import Path

    from .bid import process
    from .bid.steps import StepEvent
    from .ledger import Checker, Ledger
    from .llm import OpenAIClient
    from .store import Layout, ResultStore
    from .summaries import SummaryService
    from .web import has_api_key

    def say(e: StepEvent) -> None:
        print(f"{'bid' if e.no == 0 else bid.document(e.no).doc_id}: {e.step} {e.status} {e.detail}".rstrip(), file=sys.stderr)

    waiting = [d for d in bid.manifest().documents if d.confirmed and not d.result]
    keyed = has_api_key()  # no key: the bid is built from what is stored; every pair is recorded as not checked
    if not keyed and not waiting:
        facts = asyncio.run(process.settle(bid, None, None, say=say))
        print(f"{len(facts)} facts in the bid's list: {bid.paths.facts}")
        return 0
    client = OpenAIClient(args.model)
    summaries, ledger = SummaryService(), Ledger(bid)  # the first five summaries are written once the facts are built
    opts = process.Options(votes=args.votes, on_step=say, after_build=lambda: summaries.build_missing(ledger))
    reader = process.Reader(bid, client, ResultStore(Layout(Path(args.store))), opts=opts)
    n, failed = asyncio.run(reader.run(Checker().decisions() if keyed else None))
    for message in failed:
        print(f"{message}: failed", file=sys.stderr)
    print(f"{n} facts in the bid's list: {bid.paths.facts}")
    return 1 if failed else 0


def _bid(args) -> int:
    from pathlib import Path

    from .bid.manifest import Bid, create_bid
    from .store import Layout

    layout = Layout(Path(args.store))
    if args.bid_cmd == "create":
        print(create_bid(layout, args.name, args.deal_id).bid_id)
        return 0
    bid = Bid(layout, args.bid)
    if not bid.exists():
        print(f"no bid named {args.bid!r} in {args.store}", file=sys.stderr)
        return 1
    handlers = {"add": _bid_add, "speakers": _bid_speakers, "eval": _bid_eval, "run": _bid_run}
    if args.bid_cmd == "show":
        return _bid_show(bid)
    return handlers[args.bid_cmd](args, bid)


def _stability(args) -> int:
    from . import stability as sb

    with open(args.a) as f:
        a = json.load(f)
    with open(args.b) as f:
        b = json.load(f)
    r = sb.compare_runs(a, b)
    print(f"facts               {r['facts'][0]:5} {r['facts'][1]:5}")
    print(f"cited IDs           {r['cited_ids'][0]:5} {r['cited_ids'][1]:5}  in both {r['cited_both']}  agreement {r['id_agreement']}")
    print(f"same codes per ID   {r['same_codes']} of {r['cited_both']}  agreement {r['code_agreement']}")
    print(f"same fact_id        {r['same_fact_id']}  agreement {r['fact_id_agreement']}")
    print(f"{'code':4} {'A':>5} {'B':>5} {'IDs in both':>11}")
    for c, row in r["by_category"].items():
        print(f"{c:4} {row['a']:5} {row['b']:5} {row['ids_both']:11}")
    for (x, y), n in r["code_flips"][: args.show]:
        print(f"  {n:3} IDs filed {x or '-'} in one run, {y or '-'} in the other")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(r, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
