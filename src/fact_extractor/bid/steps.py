"""What a reading reports as it goes: one event for each step of a document (or of the bid, as document 0)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class StepEvent:
    no: int  # the document's number; 0 for the bid's own steps (plan, group, pairs, build, summaries)
    step: str  # plan, cut, extract, relate, save, group, pairs, build, summaries
    status: str  # running, done, reused, failed
    detail: str = ""


Listener = Callable[[StepEvent], None]
