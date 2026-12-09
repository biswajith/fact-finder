"""Card definitions and their prompt files: the shipped set, the kinds, and that no prompt names a test bid."""

from __future__ import annotations

import re
from importlib import resources

import pytest

from fact_extractor.summaries import card_defs as D

TEST_NAMES = ("durham", "ulster", "caldera", "info-tech", "oracle", "springfield")  # the test bids, their buyers, their notes' firm


def test_the_eight_system_cards_keep_the_old_section_keys() -> None:
    assert tuple(c.id for c in D.SYSTEM) == D.SYSTEM_IDS == ("buyer", "submission", "gates", "scoring", "questions", "contract", "requirements", "dates")
    assert all(c.kind == "system" and c.prompt and c.version == 1 for c in D.SYSTEM)


def test_the_document_type_cards_are_suggestions() -> None:
    assert [c.id for c in D.SUGGESTED] == ["buyer_told", "competitors", "changed", "forms"]
    assert all(c.kind == "suggested" for c in D.SUGGESTED)


def test_the_outline_card_is_a_mirror_that_is_never_run() -> None:
    assert (D.OUTLINE.id, D.OUTLINE.kind, D.OUTLINE.shape, D.OUTLINE.prompt) == ("outline", "mirror", "outline", "")
    assert not D.OUTLINE.runs and all(c.runs for c in (*D.SYSTEM, *D.SUGGESTED))
    assert D.shipped("outline") is D.OUTLINE and D.shipped("nope") is None


@pytest.mark.parametrize("bad", [
    dict(kind="other", prompt="x"), dict(kind="system", origin="web", prompt="x"), dict(kind="system", prompt=""),
    dict(kind="mirror", prompt="x", shape="outline"), dict(kind="mirror", prompt=""), dict(kind="system", prompt="x", shape="outline"),
])
def test_a_definition_is_checked(bad: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        D.CardDef("x", "X", 1, **bad)  # type: ignore[arg-type]


def test_there_is_a_prompt_file_for_every_prompt_card_and_no_other() -> None:
    folder = resources.files("fact_extractor.summaries").joinpath("prompts/cards")
    files = sorted(p.name.removesuffix(".md") for p in folder.iterdir() if p.name.endswith(".md"))
    assert files == sorted(c.id for c in D.SHIPPED if c.prompt)


def test_no_card_prompt_names_a_test_bid_or_its_buyer() -> None:
    for card in D.SHIPPED:
        for name in TEST_NAMES:
            assert not re.search(name, card.prompt, re.I), f"the {card.id} prompt names {name}"
