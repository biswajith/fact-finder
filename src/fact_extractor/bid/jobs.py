"""One job queue for each bid: the jobs of a bid run one at a time on a thread of their own, in the order they were
submitted, so two documents dropped together queue instead of failing. A job reports its steps as it goes (the progress
checklist shows them), and one that raises is marked `failed`; the queue goes on with the next.
"""

from __future__ import annotations

import queue
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain.records import Rec
from ..domain.types import Json
from .steps import Listener, StepEvent


KEEP_FINISHED = 3600.0  # seconds a finished job is still answered (the page asks every second until it ends)


class JobFailed(Exception):
    """Work that ends without a result for a reason the user should read as it is written."""


@dataclass
class Job:
    id: str
    bid_id: str
    status: str = "running"  # running (queued jobs too: see the first step), done, failed
    started: float = field(default_factory=time.monotonic)
    ended: float | None = None
    result: str | None = None
    run: str | None = None
    error: str | None = None
    steps: list[Rec] = field(default_factory=list)

    def view(self) -> Rec:
        end = self.ended if self.ended is not None else time.monotonic()
        steps: list[Json] = [dict(s) for s in self.steps]
        return {"status": self.status, "seconds": round(end - self.started, 1), "result": self.result, "run": self.run,
                "error": self.error, "steps": steps}


@dataclass(frozen=True)
class Outcome:
    """What a finished piece of work reports: the text for the page and the run it opens."""

    result: str
    run: str


Work = Callable[[Listener], Outcome]  # takes the step listener


class Jobs:
    """The jobs of every bid, and the thread that runs each bid's queue."""

    def __init__(self, *, keep: float = KEEP_FINISHED) -> None:
        self._jobs: dict[str, Job] = {}
        self._queues: dict[str, queue.Queue[tuple[Job, Work]]] = {}
        self._lock = threading.Lock()
        self._keep = keep

    def _forget_old(self) -> None:
        """Drop the jobs that ended more than `keep` seconds ago; called under the lock. A running job is never dropped."""
        cut = time.monotonic() - self._keep
        for job_id in [j.id for j in self._jobs.values() if j.ended is not None and j.ended < cut]:
            del self._jobs[job_id]

    def submit(self, bid_id: str, work: Work) -> str:
        """Queue `work` behind the running jobs of the bid; returns the job's ID."""
        job = Job(secrets.token_hex(8), bid_id)
        with self._lock:
            self._forget_old()
            self._jobs[job.id] = job
            waiting = bid_id in self._queues
            q = self._queues.setdefault(bid_id, queue.Queue())
            q.put((job, work))
            if waiting:
                job.steps.append({"doc_no": 0, "step": "queue", "status": "waiting", "detail": "an earlier job of this bid is running"})
            else:
                threading.Thread(target=self._drain, args=(bid_id, q), daemon=True).start()
        return job.id

    def _drain(self, bid_id: str, q: queue.Queue[tuple[Job, Work]]) -> None:
        while True:
            with self._lock:
                if q.empty():
                    del self._queues[bid_id]
                    return
                job, work = q.get()
            self._run(job, work)

    def _run(self, job: Job, work: Work) -> None:
        def note(e: StepEvent) -> None:
            with self._lock:
                job.steps.append({"doc_no": e.no, "step": e.step, "status": e.status, "detail": e.detail})

        try:
            out = work(note)
            self._finish(job, status="done", result=out.result, run=out.run)
        except JobFailed as e:
            self._finish(job, status="failed", error=str(e))
        except BaseException as e:  # the queue goes on with the next job
            self._finish(job, status="failed", error=f"{type(e).__name__}: {e}")

    def _finish(self, job: Job, **fields: str) -> None:
        with self._lock:
            for k, v in fields.items():
                setattr(job, k, v)
            job.ended = time.monotonic()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def running(self, bid_id: str) -> bool:
        with self._lock:
            return any(j.bid_id == bid_id and j.status == "running" for j in self._jobs.values())

    def running_job(self, bid_id: str) -> Job | None:
        """The job of the bid that is running now, with the steps it has reported; None when none is."""
        with self._lock:
            return next((j for j in self._jobs.values() if j.bid_id == bid_id and j.status == "running"), None)
