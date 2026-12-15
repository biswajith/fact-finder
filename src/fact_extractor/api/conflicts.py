"""The conflicts of a bid, from every origin: list, answer (several picks and/or own words, checked for clashes first; the agent
runs for own words or a pick with changes of its own), reopen (which also ends a run still going), and a run's record."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response

from ..chat import conflict_runs as runs
from ..chat.conflict_runner import choice_of, live_choices, wants_run
from ..chat.conflict_spec import Answer
from ..domain import words
from ..domain.records import Rec, sub, text
from ..summaries import card_results as card_store
from ..ledger import BadRequest, Ledger, NotFound, buyer_questions
from ..ledger.clash import all_clashes, exclusive
from ..ledger.brief import brief_of, stored_suggestions
from ..ledger.entries import Remark, picks
from ..ledger.voices import sides, sources
from .deps import BidDep, LedgerDep, Svc
from .views import clash_view
from .wire import AnswerIn, ClashRefusal, ConflictCardView, ConflictRunView, ConflictView

router = APIRouter()


def run_view(r: runs.RunRecord) -> ConflictRunView:
    return ConflictRunView.model_validate({k: v for k, v in r.to_json().items() if k != "choice"})


def latest_runs(ledger: Ledger) -> dict[str, runs.RunRecord]:
    """Each conflict's run of the answer in force (a run of an answer taken back is gone from the card)."""
    return runs.latest_by_conflict(ledger.bid, live_choices(ledger))


def rewritten_cards(svc: Svc, ledger: Ledger, c: Rec) -> list[ConflictCardView]:
    """The Overview cards re-run for the conflict's latest answer, in the Overview's order: those queued or running now, and those whose
    saved answer was written for it (reason `conflict_answered`, at or after the answer). None for a conflict that is not answered."""
    resolution = sub(c, "resolution")
    if c.get("status") != "resolved" or not resolution:
        return []
    cid, bid, results = text(c, "id"), ledger.bid, card_store.read_all(ledger.bid)
    waiting = set(svc.cards.rewriting(bid, cid))
    found: list[ConflictCardView] = []
    for card in card_store.cards_of(bid):
        now, result = svc.cards.status(bid, card.id), results.get(card.id)
        if card.id in waiting and now:
            found.append(ConflictCardView(id=card.id, title=card.title, state="queued" if now[0] == "queued" else "running"))
        elif result and result.conflict_id == cid and result.finished_at >= text(resolution, "at"):
            found.append(ConflictCardView(id=card.id, title=card.title, state="failed" if result.error else "done"))
    return found


def conflict_view(svc: Svc, ledger: Ledger, c: Rec, *, latest_run: dict[str, runs.RunRecord] | None = None) -> ConflictView:
    """A conflict with who said each of its facts, the facts as the card quotes them, what cannot be picked together, the run of its
    answer and the cards re-run after it. `latest_run` is `latest_runs(ledger)` when many are listed at once."""
    voices = ledger.voices(c)
    latest = sub(c, "resolution") or sub(c, "asked")
    state = ledger.state()
    shown, found_sides = sources(voices, state), sides(c, voices, state)
    found = (latest_run if latest_run is not None else latest_runs(ledger)).get(text(c, "id"))
    return ConflictView.model_validate({**c, "voices": voices, "sources": shown, "sides": found_sides,
                                        "suggestions": stored_suggestions(ledger, brief_of(c, shown, found_sides)),
                                        "clashes": [clash_view(x).model_dump() for x in all_clashes(c)], "exclusive": exclusive(c),
                                        "picks": picks(latest), "run": run_view(found).model_dump() if found else None,
                                        "cards": [x.model_dump() for x in rewritten_cards(svc, ledger, c)]})


@router.get("/api/bids/{bid}/conflicts")
async def list_conflicts(bid: BidDep, ledger: LedgerDep, svc: Svc) -> list[ConflictView]:
    latest = latest_runs(ledger)
    return [conflict_view(svc, ledger, c, latest_run=latest) for c in ledger.state().conflicts]


@router.get("/api/bids/{bid}/conflicts/buyer-questions")
async def buyer_questions_file(bid: BidDep, ledger: LedgerDep, format: Annotated[str, Query()] = "docx") -> Response:
    """The questions for the buyer as a file: one row for each conflict that is open and asked, in the bid's conflict order
    (No., Document, Section, Page, Question). `format` is `docx` (default) or `csv`; anything else is a 400. Declared before
    the routes with a conflict ID so its path is not taken for one."""
    if format not in ("docx", "csv"):
        raise BadRequest('format must be "docx" or "csv"')
    state = ledger.state()
    found = buyer_questions.rows(state.conflicts, lambda c: sources(ledger.voices(c), state))
    if format == "csv":
        body, media = buyer_questions.to_csv(found), "text/csv; charset=utf-8"
    else:
        body = buyer_questions.to_docx(found, bid.manifest().name)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{bid.bid_id} buyer questions.{format}"'})


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/answer", response_model=ConflictView,
             responses={409: {"model": ClashRefusal}})
async def answer(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str, body: AnswerIn) -> ConflictView:
    """Answer with several options and/or own words. 400: nothing given, an unknown or repeated option, "Ask the buyer"
    with others, "dismissed" (not a real conflict: no options, the words are the reason, no run) with options. 409: options that clash (`ledger.clash.Clashing`, answered by `api/errors.py`: the pairs and their reasons
    come back; nothing is written) or a conflict already resolved. The picks' own changes are written at once; for own words,
    or a pick that has changes, the agent then runs (`run` of the conflict that comes back is its record; the page polls the
    conflict while it is going)."""
    if body.dismissed:  # closes with no run and no changes
        if body.options:
            raise BadRequest(f'"{words.DISMISS_LABEL}" takes no options: leave them out')
        done = ledger.dismiss(conflict_id, body.text, source="ui", remark=Remark(acting_as=body.acting_as))
        svc.changed(ledger)
        return conflict_view(svc, ledger, done)
    c = ledger.state().conflict(conflict_id)
    run_id = runs.new_run_id() if c is not None and wants_run(c, body.options, body.text) else None
    done = ledger.resolve(conflict_id, None, body.text, options=body.options, source="ui", run=run_id,
                          remark=Remark(acting_as=body.acting_as))
    svc.changed(ledger)
    svc.cards.queue_after_conflict(bid, conflict_id)  # the cards its own changes made stale, at once
    if run_id is not None:
        svc.conflict_runs.start(bid, conflict_id, Answer(body.options, body.text, choice_of(ledger, run_id), run_id))
    return conflict_view(svc, ledger, done)


@router.post("/api/bids/{bid}/conflicts/{conflict_id}/reopen")
async def reopen(bid: BidDep, ledger: LedgerDep, svc: Svc, *, conflict_id: str) -> ConflictView:
    c = ledger.reopen(conflict_id, source="ui")
    await svc.conflict_runs.cancel(bid, conflict_id)
    svc.changed(ledger)
    svc.cards.queue_after_conflict(bid, conflict_id)  # the cards the answer's changes made stale go back
    return conflict_view(svc, ledger, c)


@router.get("/api/bids/{bid}/conflicts/{conflict_id}/runs/{run_id}")
async def conflict_run(bid: BidDep, ledger: LedgerDep, *, conflict_id: str, run_id: str) -> ConflictRunView:
    """The record of one run of an answer to the conflict: status, steps in words, the entries it wrote, its closing line, cost, error and times."""
    found = runs.read(bid, run_id)
    if found is None or found.conflict_id != conflict_id:
        raise NotFound(f"no run {run_id} for conflict {conflict_id}")
    return run_view(found)
