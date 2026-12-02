"""The arguments of every tool, as pydantic models. Their JSON schemas (`schema.py`) are what the model is sent.

A field the model must choose from (a category, a flag, a section) is a plain `str` here with its choices in the schema: the
code that owns the choice refuses a wrong value with its own message, as it always did. A field the schema calls required but
the tool never needed (`reason`, `kind`) is accepted without it (`soft_required`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ..domain.categories import CATEGORIES, FLAGS
from ..summaries import SECTIONS


def choice(values: Sequence[str]) -> dict[str, JsonValue]:
    return {"enum": [*values]}


def soft_required(*names: str) -> ConfigDict:
    """A model that lists `names` as required in its schema, though a call without them still runs."""

    def add(schema: dict[str, JsonValue]) -> None:
        required = schema.get("required")
        schema["required"] = [*(required if isinstance(required, list) else []), *names]

    return ConfigDict(coerce_numbers_to_str=True, json_schema_extra=add)


FactId = Annotated[str, Field(description="a fact ID such as f_0123456789")]
Category = Annotated[str, Field(json_schema_extra=choice(list(CATEGORIES)))]
Flag = Annotated[str, Field(json_schema_extra=choice(FLAGS))]
SectionKey = Annotated[str, Field(json_schema_extra=choice([s.key for s in SECTIONS]))]


class Args(BaseModel):
    """What every tool's arguments share: numbers given for text are read as text, and extra keys are ignored."""

    model_config = ConfigDict(coerce_numbers_to_str=True)


# --- reading -------------------------------------------------------------------------------------------


class SearchArgs(Args):
    query: str | None = None
    section: Annotated[str | None, Field(description="part of a section heading")] = None
    queries: Annotated[list[str] | None, Field(description="several searches in one call")] = None
    label: str | None = None
    category: Category | None = None
    flag: Flag | None = None
    status: Annotated[str | None, Field(json_schema_extra=choice(("valid", "needs_review", "conflict")))] = None
    edited: bool | None = None
    limit: int | None = None


class GetFactArgs(Args):
    fact_id: FactId | None = None
    fact_ids: Annotated[list[FactId] | None, Field(description="several facts in one call")] = None


class GetValuesArgs(Args):
    query: str | None = None
    keys: list[str] | None = None
    open: bool | None = None


class AboutArgs(Args):
    name: Annotated[str | None, Field(description="the name to look up; leave it out to list the names")] = None


class ListConflictsArgs(Args):
    status: Annotated[str | None, Field(json_schema_extra=choice(("open", "resolved")))] = None


class GetSummaryArgs(Args):
    section: SectionKey | None = None


class SummariseArgs(Args):
    about: Annotated[str, Field(description="what the customer asked to have summarised, in their words")]
    doc_no: Annotated[int | None, Field(description="only this document's facts (its number, as in d2:p4.1)")] = None
    fact_ids: Annotated[list[str] | None, Field(description="only these facts, found first with search or about", max_length=120)] = None


# --- changing ------------------------------------------------------------------------------------------


class EditFactArgs(Args):
    model_config = soft_required("reason")
    fact_id: FactId
    text: str | None = None
    category: Category | None = None
    flags: list[Flag] | None = None
    note: str | None = None
    values_removed: Annotated[bool | None, Field(description="true only when the correction itself removes figures the fact states")] = None
    reason: Annotated[str, Field(description="what the customer said")] = ""


class SetValueArgs(Args):
    model_config = soft_required("kind", "reason")
    key: str
    value: Annotated[str, Field(description="the value alone, with its unit; a date as YYYY-MM-DD")]
    kind: Annotated[str, Field(json_schema_extra=choice(("correction", "update", "decision")))] = "update"
    reason: Annotated[str, Field(description="what the customer said")] = ""
    new: bool | None = None


class DeleteFactArgs(Args):
    model_config = soft_required("reason")
    fact_id: FactId
    reason: str = ""


class AddFactArgs(Args):
    category: Category
    text: str
    flags: list[Flag] | None = None
    note: str | None = None
    citation_ids: Annotated[list[str] | None, Field(
        description="source unit IDs exactly as get_fact shows them (in a bid: d<no>:<unit>)")] = None


class RestoreFactArgs(Args):
    fact_id: FactId


class ChangeFields(Args):
    text: str | None = None
    category: Category | None = None
    flags: list[Flag] | None = None
    note: str | None = None


class ConflictChange(Args):
    model_config = ConfigDict(extra="allow", coerce_numbers_to_str=True)
    op: Annotated[str, Field(json_schema_extra=choice(("edit", "delete")))]
    fact_id: FactId
    fields: ChangeFields | None = None


class ConflictOption(Args):
    model_config = ConfigDict(extra="allow", coerce_numbers_to_str=True)
    label: str
    text: str | None = None
    changes: list[ConflictChange] | None = None


class RaiseConflictArgs(Args):
    title: str
    description: str
    fact_ids: list[FactId]
    options: list[ConflictOption]


class ResolveConflictArgs(Args):
    conflict_id: str
    option: int | None = None
    text: Annotated[str | None, Field(description="a custom answer instead of an option")] = None


class GenerateSummaryArgs(Args):
    sections: list[SectionKey] | None = None


# --- the plan ------------------------------------------------------------------------------------------


class UpdatePlanArgs(Args):
    done: Annotated[list[int] | None, Field(description="1-based step numbers now done")] = None
    revise: Annotated[list[str] | None, Field(
        description="new steps replacing the ones not yet done; leave it out to keep them")] = None


class PlanChange(Args):
    op: Annotated[str, Field(json_schema_extra=choice(("edit", "delete", "resolve")))]
    id: Annotated[str, Field(description="the fact ID, or the conflict ID for resolve")]


class ProposePlanArgs(Args):
    steps: Annotated[list[str] | None, Field(description="the steps, in order; the last one answers the customer")] = None
    findings: Annotated[str | None, Field(description="a few lines on what you found that the steps rely on, with fact IDs")] = None
    question: Annotated[str | None, Field(description="instead of steps: what to ask the customer, in plain words")] = None
    changes: Annotated[list[PlanChange] | None, Field(
        description="every fact the plan will edit or delete and every conflict it will resolve; empty when it changes "
                    "nothing. Only these can be changed while the plan runs")] = None
    assumed: Annotated[str | None, Field(
        description="one sentence on what the plan takes for granted that the customer did not say (which fact, document "
                    "or value they meant); empty when nothing is assumed")] = None
