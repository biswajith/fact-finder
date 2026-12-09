"""The bid as the app shows it, read from disk with no server and no model call.

The files under `build/` are the bid as extracted. What a user sees is that plus the ledger replayed on top, and some
answers exist only after that replay (is a card stale, which value is current, which conflicts are open). This prints them.

    OPENAI_API_KEY= uv run python .claude/skills/ayar/state.py RUNS BID cards
    OPENAI_API_KEY= uv run python .claude/skills/ayar/state.py RUNS BID values [KEY]
    OPENAI_API_KEY= uv run python .claude/skills/ayar/state.py RUNS BID conflicts
    OPENAI_API_KEY= uv run python .claude/skills/ayar/state.py RUNS BID fact FACT_ID

One JSON object per line. It only reads. The same answers come from the GET routes of a running server.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fact_extractor.bid.manifest import Bid
from fact_extractor.ledger import Ledger
from fact_extractor.store import Layout
from fact_extractor.chat.card_state import document_marks, facts_by_id, freshness
from fact_extractor.summaries import card_results

USAGE = "usage: state.py RUNS BID cards | values [KEY] | conflicts | fact FACT_ID"


def cards(ledger: Ledger) -> list[dict[str, object]]:
    """Per card: where its answer stands against the bid as it is now (not written, failed, done or stale, and why), when it was
    written, its error. Queued and running are the server's memory: never here."""
    results, facts, docs = card_results.read_all(ledger.bid), facts_by_id(ledger), document_marks(ledger.bid)
    out: list[dict[str, object]] = []
    for card in card_results.cards_of(ledger.bid):
        if not card.runs:
            continue
        result = results.get(card.id)
        fresh = freshness(card, result, facts=facts, documents=docs)
        out.append({"card": card.id, "state": fresh.state, "why": list(fresh.why), "finished_at": result.finished_at if result else None,
                    "error": result.error if result else None, "cited": len(result.cited) if result else 0})
    return out


def values(ledger: Ledger, key: str | None) -> list[dict[str, object]]:
    return [dict(v) for v in ledger.state().values if key is None or v.get("key") == key]


def conflicts(ledger: Ledger) -> list[dict[str, object]]:
    keep = ("id", "origin", "reason", "status", "title", "fact_ids", "resolution")
    return [{k: c.get(k) for k in keep} for c in ledger.state().conflicts]


def fact(ledger: Ledger, fact_id: str) -> list[dict[str, object]]:
    found = ledger.state().get(fact_id)
    if found is None:
        raise SystemExit(f"no fact {fact_id}")
    cites = [{k: c.get(k) for k in ("doc_no", "id", "page", "level", "visibility")} for c in found.get("citations", [])]
    return [{**{k: v for k, v in found.items() if k != "citations"}, "citations": cites}]


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        raise SystemExit(USAGE)
    bid = Bid(Layout(Path(argv[0])), argv[1])
    if not bid.exists():
        raise SystemExit(f"no bid {argv[1]!r} in {argv[0]}")
    ledger, what, rest = Ledger(bid), argv[2], argv[3:]
    if what == "cards":
        rows = cards(ledger)
    elif what == "values":
        rows = values(ledger, rest[0] if rest else None)
    elif what == "conflicts":
        rows = conflicts(ledger)
    elif what == "fact" and rest:
        rows = fact(ledger, rest[0])
    else:
        raise SystemExit(USAGE)
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
