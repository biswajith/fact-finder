"""The section summaries of a bid: fixed rows for each section, written by the model from the section's facts, each row
checked against the facts it cites, stale by fingerprint, rebuilt in the background."""

from __future__ import annotations

from .check import shown_rows, unverified
from .fingerprint import decisions, input_hash
from .parse import fact_numbers, parse_brief, parse_dates
from .prompt import brief_system, brief_task, from_picture, summary_prompt, system_for, user_message
from .sections import BRIEF_SECTIONS, BY_KEY, CONTRACT, DATES, ON_READ, REQUIREMENTS, SECTIONS, Section, section_facts
from .service import SummaryService
from .widget_service import WidgetService

__all__ = [
    "BRIEF_SECTIONS", "BY_KEY", "CONTRACT", "DATES", "ON_READ", "REQUIREMENTS", "SECTIONS", "Section", "SummaryService", "WidgetService",
    "brief_system", "brief_task", "decisions", "fact_numbers", "from_picture", "input_hash", "parse_brief", "parse_dates", "section_facts",
    "shown_rows", "summary_prompt", "system_for", "unverified", "user_message",
]
