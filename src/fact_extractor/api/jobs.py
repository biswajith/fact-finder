"""Reading a bid as a job: what would run (the plan, with its estimated cost), start it, and watch it."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from fastapi import APIRouter

from ..bid import intake
from ..bid import process as BP
from ..bid.jobs import JobFailed, Outcome
from ..bid.manifest import Bid
from ..bid.plan import plan
from ..bid.steps import Listener
from ..extract.pictures import PictureReader
from ..ledger import BadRequest, Ledger, NotFound
from ..llm import CallLog
from ..matrix import MatrixService
from ..store import ResultStore
from ..summaries import SummaryService, WidgetService
from ..summaries.planner import plan_overview
from .deps import BidDep, Config, Svc
from .services import Services
from .wire import JobStarted, JobView, PlanIn, PlanView, ProcessIn

router = APIRouter()
log = logging.getLogger(__name__)
VOTES = (1, 3, 5)


def check_votes(votes: int | None) -> None:
    if votes is not None and votes not in VOTES:
        raise BadRequest(f"votes must be one of {', '.join(map(str, VOTES))}")


@dataclass
class ReadingJob:
    """The work of one job: read every ready document in issue order, run RELATE again where documents were added before
    others, then GROUP, the pair check and the fact list. One event loop for the whole job."""

    svc: Services
    bid: Bid
    votes: int | None
    model: str
    loop: asyncio.AbstractEventLoop | None = None  # the server's: the cards are written there, after the job

    async def _plan(self, ledger: Ledger, writer: SummaryService) -> None:
        """Lay the Overview out (`plan_overview`) and write the widgets it added, with a service of this job: the app's own does not
        survive the job's event loop. A failure is logged and the standard Overview stays, like a failed summary."""
        try:
            planned = await plan_overview(writer.model, ledger, writer.sections(ledger))
            service = WidgetService(writer.model)
            for widget_id in planned.to_write:
                service.write(ledger, widget_id)
            await service.wait_idle()
        except Exception:
            log.exception("laying out the Overview of %s failed; the standard Overview stays", self.bid.bid_id)

    async def _go(self, say: Listener) -> tuple[int, list[str]]:
        calls = CallLog()
        ledger = self.svc.ledgers.of(self.bid)
        writer = self.svc.models.writer(calls)
        first_read = not any(d.result for d in self.bid.manifest().documents)  # a new bid: the Overview is laid out after its first read

        async def summarise() -> None:
            ledger.apply_documents()  # before the summaries, so they see what a later document changed
            await writer.build_missing(ledger)
            if first_read:
                await self._plan(ledger, writer)

        client = self.svc.models.pictures(self.model, calls)
        pictures = PictureReader(client, self.svc.layout) if client is not None else None
        opts = BP.Options(votes=self.votes, model=self.model, on_step=say, log=calls, after_build=summarise, pictures=pictures,
                         purposes=MatrixService(writer.model).roles)
        reader = BP.Reader(self.bid, self.svc.models.reader(self.model), ResultStore(self.svc.layout), opts=opts)
        return await reader.run(self.svc.checker.decisions() if self.svc.checker is not None else None)

    def __call__(self, say: Listener) -> Outcome:
        n, failed = asyncio.run(self._go(say))
        docs = [d for d in self.bid.manifest().documents if d.result]
        if not docs or not n:
            raise JobFailed("no document was extracted" + (": " + "; ".join(failed) if failed else ""))
        if self.loop is not None:  # the job is done at once; the cards are written on the server's loop, after it
            self.loop.call_soon_threadsafe(self.svc.cards.queue_after_read, self.bid)
        note = f"; failed: {'; '.join(failed)}" if failed else ""
        return Outcome(f"{n} facts from {len(docs)} documents{note}", f"_bids/{self.bid.bid_id}")


@router.post("/api/bids/{bid}/plan")
async def plan_route(bid: BidDep, svc: Svc, settings: Config, *, body: PlanIn | None = None) -> PlanView:
    """What processing would do: the documents, the calls each makes, and an estimate of tokens and dollars."""
    votes = body.votes if body else None
    check_votes(votes)
    model = (body.model if body and body.model else "") or settings.model
    return PlanView.model_validate(await asyncio.to_thread(plan, bid, ResultStore(svc.layout), votes, model=model))


def check_ready(bid: Bid) -> None:
    m = bid.manifest()
    waiting = [d for d in m.documents if d.confirmed and not d.result]
    problems = [f"d{d.no}: {', '.join(intake.ready(d))}" for d in waiting if intake.ready(d)]
    if problems:
        raise BadRequest("these documents are not ready: " + "; ".join(problems))
    if not waiting and not any(d.result for d in m.documents):
        raise BadRequest("the bid has no confirmed document")


@router.post("/api/bids/{bid}/process")
async def process_route(bid: BidDep, body: ProcessIn, svc: Svc, *, settings: Config) -> JobStarted:
    if not body.confirm:
        raise BadRequest("confirm must be true: reading the documents calls the model and spends API tokens")
    check_votes(body.votes)
    model = (body.model or "").strip() or settings.model
    svc.models.reader(model)  # refused here, with a message, when no model is available
    check_ready(bid)
    return JobStarted(job_id=svc.jobs.submit(bid.bid_id, ReadingJob(svc, bid, body.votes, model, asyncio.get_running_loop())))


@router.get("/api/jobs/{job}")
async def job_route(job: str, svc: Svc) -> JobView:
    found = svc.jobs.get(job)
    if found is None:
        raise NotFound("no such job")
    return JobView.model_validate(found.view())
