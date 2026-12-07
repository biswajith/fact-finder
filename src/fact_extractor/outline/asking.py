"""One model call of an outline step: buyer's words only, a JSON object back, and every failure kept as a fault of the step.

The steps never see the client: they call `Asker.call` and get the parsed answer (None when the call failed or the answer is
not a JSON object) and the raw text. Nothing is repaired here.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec
from ..llm.completion import CompletionClient
from ..summaries.define import json_object
from .errors import OutlineError
from .texts import EFFORT, MAX_TOKENS


@dataclass
class Asker:
    """Asks the model for the steps of one outline run, and keeps what went wrong."""

    client: CompletionClient
    internal_texts: Sequence[str] = ()  # facts from our own notes and calls: never in a prompt
    internal_names: Sequence[str] = ()  # the IDs and file names of those documents: never in a prompt
    progress: Callable[[str], None] | None = None  # told what the run is doing, in plain words, for the customer to see
    faults: list[Rec] = field(default_factory=list)  # {"step", "fault"}
    calls: Counter[str] = field(default_factory=Counter)  # calls by step ("3-place", "5-plan")
    prompts_checked: int = 0

    def fault(self, step: str, what: str) -> None:
        self.faults.append({"step": step, "fault": what})

    def say(self, what: str) -> None:
        if self.progress is not None:
            self.progress(what)

    def check_buyer_only(self, prompt: str) -> None:
        """OutlineError when a prompt holds an internal fact or names an internal document: the run stops, nothing is sent."""
        for t in self.internal_texts:
            if t in prompt:
                raise OutlineError(f"an internal fact is in a prompt: {t[:60]}")
        for n in self.internal_names:
            if n in prompt:
                raise OutlineError(f"an internal document is named in a prompt: {n}")
        self.prompts_checked += 1

    async def call(self, step: str, system: str, user: str, *, purpose: str) -> tuple[Rec | None, str]:
        """One call. (the JSON object or None, the raw answer). A failed call or an answer that is not JSON is a fault of the step."""
        self.check_buyer_only(system + "\n" + user)
        self.calls["-".join(step.split("-")[:2])] += 1
        try:
            raw = await self.client.ask(system, user, purpose, effort=EFFORT, max_tokens=MAX_TOKENS)
        except Exception as e:  # noqa: BLE001 - any failure of the call is the step's fault, and the run goes on without it
            self.fault(step, f"the call failed: {type(e).__name__}: {e}")
            return None, ""
        try:
            return json_object(raw), raw
        except ValueError as e:
            self.fault(step, f"the answer is not JSON: {e}")
            return None, raw
