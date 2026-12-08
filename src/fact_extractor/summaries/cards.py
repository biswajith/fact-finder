"""The cards the assistant plans from the kinds of document read in a bid (summaries/prompts/planned-cards.md).

A kind is a short name (`buyer_told`, `competitors`, `changed`, `forms`): the card's title, what it shows, which facts it is
written from (categories and the document types they must come from) and how it is drawn. The card is an ordinary widget of
the bid whose definition has `planned` set to its kind (`widgets.py`). Which kinds a bid has is decided by the documents it
holds and the facts they gave, never by a model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..bid.manifest import Bid
from ..domain.records import Rec, text
from ..domain.types import Json
from ..text.templates import PromptFileError, load_sections
from . import widgets as w

KINDS = ("buyer_told", "competitors", "changed", "forms")
_FIELDS = ("title", "about", "codes", "playbooks", "shape", "columns", "seen")
_WORDS = load_sections("fact_extractor.summaries", "prompts/planned-cards.md", names=KINDS)


@dataclass(frozen=True)
class PlannedCard:
    kind: str
    title: str
    about: str  # the task the writer is given
    codes: tuple[str, ...]
    playbooks: tuple[str, ...]  # the document types its facts come from
    shape: str
    columns: tuple[str, ...]
    seen: str  # what was read, for the "why" line: "a call transcript or our deal notes"


def _list(raw: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in raw.split(",") if x.strip())


def _card(kind: str, body: str) -> PlannedCard:
    said = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in body.split("\n"))}
    if not set(said) <= set(_FIELDS) or any(f not in said for f in ("title", "about", "playbooks", "shape", "seen")):
        raise PromptFileError(f"prompts/planned-cards.md ## {kind}: fields {sorted(said)}, the code reads {list(_FIELDS)}")
    return PlannedCard(kind, said["title"], said["about"], _list(said.get("codes", "")), _list(said["playbooks"]),
                       said["shape"], _list(said.get("columns", "")), said["seen"])


CARDS: dict[str, PlannedCard] = {k: _card(k, _WORDS[k]) for k in KINDS}


def scope(card: PlannedCard) -> Rec:
    codes: list[Json] = [*card.codes]
    kinds: list[Json] = [*card.playbooks]
    return w.scope_of({"codes": codes, "playbooks": kinds})


def definition(card: PlannedCard) -> Rec:
    """A new widget definition for the card, ready to be added to a bid."""
    fields: Rec = {"title": card.title, "about": card.about, "scope": scope(card), "refresh": "on_open",
                   "columns": [*card.columns]}
    return w.definition(fields, shape=card.shape, made="Planned by the assistant from the documents read", planned=card.kind)


def facts_of(card: PlannedCard, facts: Sequence[Rec]) -> list[Rec]:
    return w.select(scope(card), facts)


def present(bid: Bid, card: PlannedCard) -> bool:
    """Whether a document of one of the card's types was read in the bid."""
    return any(d.result and d.playbook.split("@")[0] in card.playbooks for d in bid.manifest().documents)


def planned_kinds(bid: Bid) -> set[str]:
    """The kinds the bid's own widgets already hold."""
    return {text(d, "planned") for d in w.on_bid(bid) if text(d, "planned")}
