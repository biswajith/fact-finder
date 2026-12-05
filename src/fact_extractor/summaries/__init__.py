"""The section summaries of a bid: fixed rows for each section, written by the model from the section's facts, each row
checked against the facts it cites, stale by fingerprint, rebuilt in the background."""

from __future__ import annotations

from .check import shown_rows, unverified
from .fingerprint import Change, changes, input_hash
from .parse import change_ids, fact_numbers, parse_brief, parse_dates
from .prompt import brief_system, brief_task, from_picture, summary_prompt, system_for, user_message
from .sections import BRIEF_SECTIONS, BY_KEY, CONTRACT, DATES, ON_READ, REQUIREMENTS, SECTIONS, Section, section_facts
from .service import SummaryService
from .widget_service import WidgetService

__all__ = [
    "BRIEF_SECTIONS", "BY_KEY", "CONTRACT", "DATES", "ON_READ", "REQUIREMENTS", "SECTIONS", "Section", "SummaryService", "WidgetService",
    "Change", "brief_system", "brief_task", "change_ids", "changes", "fact_numbers", "from_picture", "input_hash", "parse_brief", "parse_dates", "section_facts",
    "shown_rows", "summary_prompt", "system_for", "unverified", "user_message",
]
