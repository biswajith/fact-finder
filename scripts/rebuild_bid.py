"""Recreate the Durham and Ulster bids from `examples/multi-doc` and the two RFP PDFs.

This makes live model calls and costs tokens: run it with OPENAI_API_KEY set.

    uv run python scripts/rebuild_bid.py [durham] [ulster] [--runs runs] [--votes N]

For each bid: the documents are added and confirmed, the speakers of the call are read, placed on a side as the model
proposes (and the team list says) and confirmed, then every document is read, related, grouped, pair-checked and built. The
steps are the ones `fact-extractor bid run` makes (`api/reading.read_bid`). `rebuild` takes the models as arguments, so it is tested on a scripted one
(tests/test_rebuild_bid.py).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Doc:
    path: str  # relative to the repository
    playbook: str
    date: str | None = None  # the issue date, when the file does not say it in a way the rules read
    number: int | None = None


@dataclass(frozen=True)
class BidSpec:
    bid_id: str
    name: str
    docs: tuple[Doc, ...]
    team: tuple[str, ...] = ()  # people on our side, so the call's speakers are placed without the model


SPECS = {
    "durham": BidSpec("durham", "Durham", (
        Doc("RFP24 0031 for Oracle ERP Implementation Partner - Addendum 1.pdf", "rfp", "2024-05-10"),
        Doc("examples/multi-doc/durham-call-2024-07-24.txt", "call-transcript", "2024-07-24"),
        Doc("examples/multi-doc/durham-deal-notes.md", "deal-notes", "2024-07-26"),
    )),
    "ulster": BidSpec("ulster", "Ulster", (
        Doc("RFP-UC26-039 ACTUARIAL SERVICES FOR ULSTER COUNTY SELF INSURANCE PLAN.pdf", "rfp"),
        Doc("examples/multi-doc/ulster-call-2026-08-12.txt", "call-transcript", "2026-08-12"),
        Doc("examples/multi-doc/ulster-deal-notes.md", "deal-notes"),
    )),
}


def _fields(doc: Doc, proposed_date: str | None) -> dict:
    return {"playbook": doc.playbook, "issue_date": doc.date or proposed_date, "confirmed": True,
            **({"issue_number": doc.number} if doc.number is not None else {})}


async def _confirm_speakers(bid, no: int, client) -> None:
    from fact_extractor.bid import intake, process

    await process.read_voices(bid, no, client)
    await process.suggest_speakers(bid, no, client)
    d = bid.document(no)
    given = [{"id": s.id, "side": s.proposed} for s in d.speakers]
    intake.update_document(bid, no, speakers=given, speakers_confirmed=True)


async def rebuild(spec: BidSpec, root: Path, models, decisions, *, model: str, votes: int | None = None, base: Path = REPO,
                  say=lambda e: None, layers: str | None = None,
                  output: str | None = None, json_shape: str | None = None):
    """Make the bid `spec` in the runs folder `root` and read it. Returns the bid and the number of facts."""
    from fact_extractor.api.reading import read_bid
    from fact_extractor.bid import intake, process
    from fact_extractor.bid.manifest import create_bid
    from fact_extractor.ledger import Ledger
    from fact_extractor.store import Layout

    layout = Layout(root)
    bid = create_bid(layout, spec.name)
    if bid.bid_id != spec.bid_id:
        raise SystemExit(f"a bid called {spec.bid_id!r} already exists in {root}; move it away first")
    bid.edit(lambda m: setattr(m, "team", [{"name": n, "role": ""} for n in spec.team]))
    for doc in spec.docs:
        path = base / doc.path
        added = intake.add_document(bid, path.read_bytes(), path.name)
        proposed = added.issue_date
        intake.update_document(bid, added.no, **_fields(doc, proposed))
        if doc.playbook == "call-transcript":
            await _confirm_speakers(bid, added.no, models.reader(model))
    opts = process.Options(votes=votes, layers=layers, output=output, json_shape=json_shape, model=model, on_step=say)
    n, failed = await read_bid(bid, Ledger(bid), models, opts=opts, decisions=decisions)
    if failed:
        raise SystemExit("failed: " + "; ".join(failed))
    return bid, n


async def rebuild_all(specs, root: Path, models, decisions, *, model: str, votes: int | None = None, say=lambda e: None, out=print,
                      layers: str | None = None, output: str | None = None, json_shape: str | None = None):
    """Rebuild each bid in turn inside the caller's one event loop.

    The clients keep a pool of connections that belong to the loop that opened them, so every bid must run in the same loop:
    one `asyncio.run` per bid made the second bid fail with "Event loop is closed".
    """
    for spec in specs:
        bid, n = await rebuild(spec, root, models, decisions, model=model, votes=votes, say=say, layers=layers,
                              output=output, json_shape=json_shape)
        out(f"{spec.bid_id}: {n} facts in {bid.paths.facts}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("bids", nargs="*", choices=list(SPECS))
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--votes", type=int, default=None)
    ap.add_argument("--layers", choices=("joined", "split"), default=None)
    ap.add_argument("--output", choices=("lines", "json"), default=None)
    ap.add_argument("--json-shape", choices=("array", "object"), default=None)
    args = ap.parse_args(argv)
    sys.path.insert(0, str(REPO / "src"))
    from fact_extractor.ledger import Checker
    from fact_extractor.api.services import ProviderModels
    from fact_extractor.llm import OpenAIDecisionsClient
    from fact_extractor.settings import Settings, apply_dotenv

    apply_dotenv(REPO / ".env")
    settings = Settings.load()
    models, checker = ProviderModels(settings), Checker(OpenAIDecisionsClient(settings.decisions_model))

    def say(e) -> None:
        print(f"{e.no}: {e.step} {e.status} {e.detail}".rstrip(), file=sys.stderr)

    specs = [SPECS[name] for name in args.bids or list(SPECS)]
    asyncio.run(rebuild_all(specs, Path(args.runs), models, checker.decisions(), model=settings.model, votes=args.votes, say=say, layers=args.layers,
                          output=args.output, json_shape=args.json_shape))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
