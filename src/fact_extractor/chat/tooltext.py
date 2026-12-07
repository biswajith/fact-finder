"""What each tool says about itself to the model: the description sent with its schema.

The wording is measured (`fact-extractor eval chat`); change it only with a measurement. The words are the entries of `prompts/tools.md`; each is one constant so that the tool table in `tools.py` stays short.
"""

from __future__ import annotations

from ..text.templates import load_sections

_NAMES = (
    "SEARCH",
    "GET_FACT",
    "EDIT_FACT",
    "GET_VALUES",
    "ABOUT",
    "SET_VALUE",
    "SUMMARISE",
    "CHART",
    "CALENDAR",
    "TABLE",
    "ASK_CUSTOMER",
    "DELETE_FACT",
    "ADD_FACT",
    "RESTORE_FACT",
    "LIST_CONFLICTS",
    "RAISE_CONFLICT",
    "RESOLVE_CONFLICT",
    "GET_SUMMARY",
    "FACTS_NOT_IN_SUMMARY",
    "GENERATE_SUMMARY",
    "GET_MATRIX",
    "PLACE_MATRIX_ROWS",
    "ANSWER_MATRIX_ROWS",
    "EXCLUDE_MATRIX_ROWS",
    "UPDATE_PLAN",
    "PROPOSE_PLAN",
)
_TEXTS = load_sections("fact_extractor.chat", "prompts/tools.md", names=_NAMES)

SEARCH = _TEXTS["SEARCH"]
GET_FACT = _TEXTS["GET_FACT"]
EDIT_FACT = _TEXTS["EDIT_FACT"]
GET_VALUES = _TEXTS["GET_VALUES"]
ABOUT = _TEXTS["ABOUT"]
SET_VALUE = _TEXTS["SET_VALUE"]
SUMMARISE = _TEXTS["SUMMARISE"]
CHART = _TEXTS["CHART"]
CALENDAR = _TEXTS["CALENDAR"]
TABLE = _TEXTS["TABLE"]
ASK_CUSTOMER = _TEXTS["ASK_CUSTOMER"]
DELETE_FACT = _TEXTS["DELETE_FACT"]
ADD_FACT = _TEXTS["ADD_FACT"]
RESTORE_FACT = _TEXTS["RESTORE_FACT"]
LIST_CONFLICTS = _TEXTS["LIST_CONFLICTS"]
RAISE_CONFLICT = _TEXTS["RAISE_CONFLICT"]
RESOLVE_CONFLICT = _TEXTS["RESOLVE_CONFLICT"]
GET_SUMMARY = _TEXTS["GET_SUMMARY"]
FACTS_NOT_IN_SUMMARY = _TEXTS["FACTS_NOT_IN_SUMMARY"]
GENERATE_SUMMARY = _TEXTS["GENERATE_SUMMARY"]
GET_MATRIX = _TEXTS["GET_MATRIX"]
PLACE_MATRIX_ROWS = _TEXTS["PLACE_MATRIX_ROWS"]
ANSWER_MATRIX_ROWS = _TEXTS["ANSWER_MATRIX_ROWS"]
EXCLUDE_MATRIX_ROWS = _TEXTS["EXCLUDE_MATRIX_ROWS"]
UPDATE_PLAN = _TEXTS["UPDATE_PLAN"]
PROPOSE_PLAN = _TEXTS["PROPOSE_PLAN"]
