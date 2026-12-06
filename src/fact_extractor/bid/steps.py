"""What a reading reports as it goes: one event for each step of a document (or of the bid, as document 0)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class StepEvent:
    no: int  # the document's number; 0 for the bid's own steps (plan, group, pairs, rules, build, summaries)
    step: str  # plan, cut, roles, extract, relate, save, group, pairs, rules, build, summaries, queue (the job waits for an earlier one)
    status: str  # running, done, reused, failed
    detail: str = ""


Listener = Callable[[StepEvent], None]
