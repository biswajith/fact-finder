"""Conflicts and their options (data only)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from .types import ConflictId, FactId, Json

ConflictOrigin = Literal["check", "xref", "relate", "ladder", "pair", "consistency", "key", "raised", "team", "policy"]
ConflictStatus = Literal["open", "resolved"]


@dataclass(frozen=True)
class ConflictOption:
    """One way to settle a conflict. `changes` are the ledger changes choosing it makes (`edit`, `delete`, `set_value`, `retire`);
    an option that promises something in its words carries the change that does it (DECISIONS 9.11)."""

    label: str
    changes: tuple[Mapping[str, Json], ...] = ()
    text: str = ""
    citation: Mapping[str, Json] | None = None
    question: bool = False  # the option is to ask the buyer; it changes nothing
    effect: str = ""  # what choosing it does, in words, when the general wording for its changes would be wrong (company rules)


@dataclass(frozen=True)
class Conflict:
    id: ConflictId
    origin: ConflictOrigin
    kind: str
    title: str
    fact_ids: tuple[FactId, ...]
    options: tuple[ConflictOption, ...] = ()
    status: ConflictStatus = "open"
    description: str = ""
    reason: str = ""  # the word the ID is made from (document conflicts only)
    doc_id: str = ""  # the document whose statement raised it
    closed_by: str = ""  # a later buyer document that settled it
    rule: Mapping[str, Json] | None = None  # the company rule a `policy` conflict is about ({id, name, words, approver, no_exceptions}); none for any other

