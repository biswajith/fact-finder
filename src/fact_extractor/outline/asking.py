"""One model call of an outline step: buyer's words only, a JSON object back, and every failure kept as a fault of the step.

The steps never see the client: they call `Asker.call` and get the parsed answer (None when the call failed or the answer is
not a JSON object) and the raw text. Nothing is repaired here. The Asker is also who the run tells what it is doing: progress lines
(`say`, `step`) and the outline as it is built (`show`, the events of `building.py`), each to its own callback (`Watch`).
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..domain.jsontext import json_object
from ..domain.records import Rec
from ..llm.completion import CompletionClient
from .building import Seen
from .errors import OutlineError
from .texts import EFFORT, MAX_TOKENS

STEP = "Step {k} of {n}: {name}"  # the head line of a stage: the web groups the lines said after it under it, by this exact form


def step_line(k: int, n: int, name: str) -> str:
    return STEP.format(k=k, n=n, name=name)


@dataclass(frozen=True)
class Watch:
    """Who is told as an outline run goes: `progress` gets each line in plain words, `build` each event of the outline as it is built
    (`building.py`). Either may be None: nothing is told."""

    progress: Callable[[str], None] | None = None
    build: Callable[[Rec], None] | None = None


@dataclass
class Asker:
    """Asks the model for the steps of one outline run, and keeps what went wrong."""

    client: CompletionClient
    internal_texts: Sequence[str] = ()  # facts from our own notes and calls: never in a prompt
    internal_names: Sequence[str] = ()  # the IDs and file names of those documents: never in a prompt
    progress: Callable[[str], None] | None = None  # told what the run is doing, in plain words, for the customer to see
    build: Callable[[Rec], None] | None = None  # told the outline as it is built, one event at a time (`building.py`)
    seen: Seen = field(default_factory=Seen)  # what the page was last shown of the outline, and the title of every part key met
    faults: list[Rec] = field(default_factory=list)  # {"step", "fault"}
    calls: Counter[str] = field(default_factory=Counter)  # calls by step ("3-place", "5-plan")
    timings: list[Rec] = field(default_factory=list)  # {"step", "started", "seconds", "ok"}: one per model call, in the order they ended
    began: float = field(default_factory=time.monotonic)  # when this run started: `started` of a timing counts from here

    def fault(self, step: str, what: str) -> None:
        self.faults.append({"step": step, "fault": what})

    def timed(self, step: str, t0: float, *, ok: bool) -> None:
        """Keep how long one model call took (only the call, not reading its answer), and when it began; calls run at once overlap."""
        self.timings.append({"step": step, "started": round(t0 - self.began, 1), "seconds": round(time.monotonic() - t0, 1), "ok": ok})

    def say(self, what: str) -> None:
        if self.progress is not None:
            self.progress(what)

    def step(self, k: int, n: int, name: str) -> None:
        """The head line of stage k of n: every line said until the next head belongs to it."""
        self.say(step_line(k, n, name))

    @property
    def building(self) -> bool:
        return self.build is not None

    def show(self, event: Rec) -> None:
        """Send one event of the outline as it is built. OutlineError, and nothing sent, when it holds an internal fact or names an
        internal document: like a prompt, it is buyer's words only."""
        if self.build is None:
            return
        shown = json.dumps(event, ensure_ascii=False)
        for t in [*self.internal_texts, *self.internal_names]:
            if t in shown:
                raise OutlineError(f"an internal fact or document is in what the outline page is shown: {t[:60]}")
        self.build(event)

    def check_buyer_only(self, prompt: str) -> None:
        """OutlineError when a prompt holds an internal fact or names an internal document: the run stops, nothing is sent."""
        for t in self.internal_texts:
            if t in prompt:
                raise OutlineError(f"an internal fact is in a prompt: {t[:60]}")
        for n in self.internal_names:
            if n in prompt:
                raise OutlineError(f"an internal document is named in a prompt: {n}")

    async def call(self, step: str, system: str, user: str, *, purpose: str) -> tuple[Rec | None, str]:
        """One call. (the JSON object or None, the raw answer). A failed call or an answer that is not JSON is a fault of the step."""
        self.check_buyer_only(system + "\n" + user)
        self.calls["-".join(step.split("-")[:2])] += 1
        t0 = time.monotonic()
        try:
            raw = await self.client.ask(system, user, purpose, effort=EFFORT, max_tokens=MAX_TOKENS)
        except Exception as e:  # noqa: BLE001 - any failure of the call is the step's fault, and the run goes on without it
            self.timed(step, t0, ok=False)
            self.fault(step, f"the call failed: {type(e).__name__}: {e}")
            return None, ""
        self.timed(step, t0, ok=True)
        try:
            return json_object(raw), raw
        except ValueError as e:
            self.fault(step, f"the answer is not JSON: {e}")
            return None, raw
