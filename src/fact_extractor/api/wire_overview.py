"""The wire models of the assistant's arrangement of an Overview (`arrangement.py`); the layout's own are in `wire.py`."""

from __future__ import annotations

from typing import Literal

from .wire import Wire


class WhyLine(Wire):
    """Why a card is on the Overview or left off: a line built from counts by code, never by a model."""

    key: str
    title: str
    kind: str
    text: str


class SuggestionView(Wire):
    """What the assistant would do now, derived from the bid as it is: show a card left off, or add one for a document read."""

    id: str
    kind: Literal["show", "add"]
    key: str
    title: str
    text: str


class ArrangementView(Wire):
    """How the assistant laid out the bid's Overview. `planned` is false for a bid it did not lay out: every other field is then empty."""

    planned: bool
    planned_by: str = ""
    planned_at: str = ""
    role: str = ""
    roles: list[str] = []  # the roles the Overview can be read as
    arranged_by_reader: bool = False  # the reader moved or hid a card by hand: the assistant only suggests from then on
    standard: bool = False  # the standard Overview is shown, the assistant's layout kept for the way back
    why: list[WhyLine] = []
    left_off: list[str] = []  # the built-in cards left off, by key
    suggestions: list[SuggestionView] = []
    locked: list[str] = []  # the cards that may not be hidden


class ArrangementRoleIn(Wire):
    role: str


class ArrangementStandardIn(Wire):
    standard: bool


class SuggestionAnswerIn(Wire):
    accept: bool
