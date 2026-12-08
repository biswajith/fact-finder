"""The outline shown while it is built: the events a full run, an edit and an answer send, in order, with the outline itself the same
with or without anyone told. No real model is called."""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from outlinekit import make_bid, make_rich_bid
from runkit import SAME, bot, carrying_out, place_answer, plain_bot, plain_outline, rich_bot

from fact_extractor.domain.records import Rec
from fact_extractor.outline import OutlineError, Watch, edit_outline, make_outline, page_record
from fact_extractor.outline.asking import Asker
from fact_extractor.outline.building import in_words
from fact_extractor.outline.gather import gather, internal_guard
from fact_extractor.outline.texts import PLACE

ITEM_FIELDS = ["label", "text", "list", "main", "also", "where"]
MERGE_REASON = "both describe the monthly service"


def merging(user: str, n: int) -> Rec:
    """A repair agent that settles the open finding by merging the management part into the price form."""
    found = re.search(r"^OPEN FINDINGS.*\n(\S+) \|", user, re.M)
    if found is None or found.group(1) == "(none)":
        return {"calls": []}
    return {"calls": [{"tool": "merge_parts", "keep": "S3", "drop": "S2", "finding": found.group(1), "reason": MERGE_REASON}]}


async def built(tmp_path, model, *, bidder=make_rich_bid) -> tuple[Rec, list[Rec], list[tuple[str, object]]]:
    """(the record, the build events, every line and event told, in order: ("say", line) or ("show", event))."""
    told: list[tuple[str, object]] = []
    events: list[Rec] = []
    ledger, view = bidder(tmp_path)

    def show(e: Rec) -> None:
        events.append(e)
        told.append(("show", e))

    record = await make_outline(model, ledger, view, about="the whole response",
                                watch=Watch(progress=lambda line: told.append(("say", line)), build=show))
    return record, events, told


def kinds(events: list[Rec]) -> list[str]:
    return [e["kind"] for e in events]


def without_time(record: Rec) -> Rec:
    return {k: v for k, v in record.items() if k != "created"}


async def test_a_full_run_shows_what_it_read_the_parts_the_items_each_fix_and_each_written_part_in_order(tmp_path):
    record, events, told = await built(tmp_path, rich_bot(review_all=SAME, repair=merging))
    assert kinds(events) == ["read", "prescribed", "parts", "items", "items", "finding", "parts", "items", "finding", "finding",
                             "written", "written"]
    read, prescribed, parts = events[:3]
    assert read == {"kind": "read", "counts": {"requirements": 7, "gates": 3, "criteria": 2, "rules": 0}}
    assert prescribed == {"kind": "prescribed", "titles": ["3 Technical", "4 Management", "Form P Price form"]}
    assert parts["parts"][2] == {"key": "S3", "title": "Form P Price form", "group": "", "added": False, "purpose": parts["parts"][2]["purpose"]}
    assert [p["key"] for p in parts["parts"]] == ["S1", "S2", "S3"] and parts["parts"][2]["purpose"].startswith("Prices every line")
    placed = [x for e in events[3:5] for x in e["items"]]  # the two batches (requirements and gates, then statements), as each finished
    asked = [x["label"] for x in record["items"] if not (x["list"] == "requirement" and x["same_as"])]
    assert sorted(x["label"] for x in placed) == sorted(asked) and len(placed) == len(asked)  # every placed label, exactly once
    shown = {x["label"]: x for x in placed}
    assert list(shown["R1"]) == ITEM_FIELDS
    assert shown["R1"] | {"text": ""} == {"label": "R1", "text": "", "list": "requirement", "main": "S1", "also": ["S2"], "where": "part"}
    assert (shown["C2"]["where"], shown["C2"]["main"], shown["R5"]["where"], shown["C1"]["main"], shown["C1"]["also"]) == (
        "whole", "", "left_out", "", ["S1"])
    opened, merged, moved, did, fixed = events[5:10]
    words = "4 Management and Form P Price form look like the same thing"
    assert (opened["state"], opened["text"], opened["did"]) == ("open", words, [])
    assert [p["key"] for p in merged["parts"]] == ["S1", "S3"]  # the parts in full again after the merge
    assert moved == {"kind": "items", "items": [shown["R1"] | {"also": ["S3"]}]}  # only the item whose place changed
    line = "Merged 4 Management into Form P Price form; 1 item(s) now placed at Form P Price form"
    assert (did["id"], did["state"], did["did"]) == (opened["id"], "open", [line])
    assert (fixed["id"], fixed["state"], fixed["did"]) == (opened["id"], "fixed", [line])
    assert ("say", line) in told and told.index(("say", line)) < told.index(("show", merged))  # said as it is made, then shown
    page = {p["key"]: p["plan"] for p in page_record({"id": "o_0123456789", **record}, closed={}, links=[])["parts"]}
    assert {e["part"]: e["plan"] for e in events[10:]} == page and set(page) == {"S1", "S3"}  # the plan in the page's shape


async def test_an_item_left_unplaced_after_both_asks_is_shown_as_not_placed_once_every_batch_is_in(tmp_path):
    _, events, told = await built(tmp_path, bot(place=lambda user, n: place_answer(user, skip=("R3",))), bidder=make_bid)
    assert kinds(events)[:6] == ["read", "prescribed", "parts", "items", "items", "items"]
    after = events[5]
    assert after["items"] == [{"label": "R3", "text": after["items"][0]["text"], "list": "requirement", "main": "", "also": [],
                               "where": "not_placed"}]
    assert told.index(("say", "Placed 9 of 11 items; 1 kept out of the parts; 1 not placed")) < told.index(("show", after))
    assert sum(1 for e in events if e["kind"] == "items" for x in e["items"] if x["label"] == "R3") == 1


class SecondFirst:
    """A model whose first placing batch answers only once the second has answered: the batches finish in the other order."""

    def __init__(self, model) -> None:
        self.inner, self.second = model, asyncio.Event()

    async def ask(self, system: str, user: str, purpose: str = "", **kw: object) -> str:
        if system == PLACE and "| criterion |" not in user.split("ITEMS (label")[1]:
            await self.second.wait()
        got = await self.inner.ask(system, user, purpose)
        if system == PLACE and "| criterion |" in user.split("ITEMS (label")[1]:
            self.second.set()
        return got


async def test_each_batch_is_shown_as_it_finishes_and_the_outline_is_the_same_whatever_the_order(tmp_path):
    first, events, _ = await built(tmp_path / "a", SecondFirst(rich_bot()))
    statements, others = [e["items"] for e in events if e["kind"] == "items"][:2]
    assert {x["list"] for x in statements} == {"criterion"} and "criterion" not in {x["list"] for x in others}  # the second batch first
    second, _, _ = await built(tmp_path / "b", rich_bot())
    assert without_time(first) == without_time(second)


async def test_the_record_is_the_same_with_and_without_anyone_told(tmp_path):
    told, _, _ = await built(tmp_path / "a", rich_bot(review_all=SAME, repair=merging))
    ledger, view = make_rich_bid(tmp_path / "b")
    alone = await make_outline(rich_bot(review_all=SAME, repair=merging), ledger, view, about="the whole response")
    assert without_time(told) == without_time(alone)


async def test_no_event_holds_an_internal_fact_or_names_an_internal_document(tmp_path):
    ledger, view = make_bid(tmp_path)
    texts, names = internal_guard(ledger, gather(ledger.bid, ledger, view))
    _, events, _ = await built(tmp_path / "run", rich_bot(review_all=SAME, repair=merging))
    shown = json.dumps(events, ensure_ascii=False)
    assert texts and not any(t in shown for t in [*texts, *names])
    sent: list[Rec] = []
    asker = Asker(bot(), texts, names, build=sent.append)
    with pytest.raises(OutlineError, match="an internal fact or document is in what the outline page is shown"):
        asker.show({"kind": "finding", "id": "I1", "text": f"as {texts[0]}", "state": "open", "did": []})
    assert sent == []


def test_part_keys_read_as_titles_and_item_labels_stay():
    names = {"S2": "4 Management", "S3": "Pricing (Form B)", "V1": "Volume 1"}
    assert in_words("Merged S2 (4 Management) into S3 (Pricing (Form B)); R1, G2 now at S3 in V1; S9 unknown", names) == (
        "Merged 4 Management into Pricing (Form B); R1, G2 now at Pricing (Form B) in Volume 1; S9 unknown")


# ---- the shorter runs
async def test_an_edit_opens_with_the_outline_as_it_stood_then_shows_its_instruction_its_fixes_and_the_parts_written_again(tmp_path):
    ledger, view, record = await plain_outline(tmp_path)
    events: list[Rec] = []
    move = [[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}], [{"tool": "done"}]]
    model = plain_bot(repair=carrying_out(move))
    got = await edit_outline(model, ledger, view, record=record, words="answer R3 in the price form", watch=Watch(build=events.append))
    assert got.record is not None
    assert kinds(events)[:3] == ["parts", "items", "finding"] and kinds(events)[-2:] == ["written", "written"]
    assert [p["key"] for p in events[0]["parts"]] == ["S1", "S2", "S3"]
    assert {x["label"] for x in events[1]["items"]} == set(record["repair"]["after"]["placements"])  # the whole draft, once
    moved = next(e for e in events if e["kind"] == "items" and e is not events[1])
    assert [(x["label"], x["main"]) for x in moved["items"]] == [("R3", "S3")]
    findings = [e for e in events if e["kind"] == "finding"]
    assert {f["id"] for f in findings} == {"I1"} and findings[-1]["state"] == "fixed" and len(findings[-1]["did"]) == 2
    assert sorted(e["part"] for e in events if e["kind"] == "written") == ["S1", "S3"]

