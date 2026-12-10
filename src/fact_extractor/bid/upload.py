"""Putting a file into a bid: store it, let the model say what it is (one small call), and for a call transcript say who
speaks and on which side. A model call that fails leaves what the rules proposed. Also: the lines of a call with their
speakers."""

from __future__ import annotations

import asyncio

from .. import playbooks
from ..domain.errors import Refused
from ..domain.records import Rec
from ..extract import classify
from ..llm import LLMClient
from ..read import plain_text, read_bytes, tag
from . import intake
from .manifest import Bid, BidDocument
from .process import read_voices, suggest_speakers


async def propose_by_model(bid: Bid, doc: BidDocument, data: bytes, *, client: LLMClient) -> BidDocument:
    """The model's reading of what the file is, checked part by part (`classify.by_model`); the rules' proposal stays when it
    cannot answer."""
    try:
        words = await asyncio.to_thread(plain_text, data, doc.file_name, words=classify.FIRST_WORDS, pages=5)
        got = await classify.by_model(doc.file_name, words, client, rules=doc.proposed) if words.strip() else None
        if got is not None:
            return await asyncio.to_thread(intake.set_proposal, bid, doc.no, got, prompt=classify.classify_prompt())
    except Exception:  # one small call; any failure leaves the rules' proposal
        pass
    return doc


async def suggest(bid: Bid, no: int, client: LLMClient | None) -> bool:
    """For an unconfirmed call: ask the model who speaks each line (when that is not known yet), then who is on which side.
    Any failure leaves what was there. True when the sides were proposed."""
    d = bid.document(no)
    if client is None or d.speakers_confirmed or d.result or not playbooks.load(d.playbook).spoken:
        return False
    try:
        if not d.voices and await read_voices(bid, no, client) is None:
            return False
        return await suggest_speakers(bid, no, client) is not None
    except Exception:
        return False


async def add_file(bid: Bid, data: bytes, file_name: str, *, small: LLMClient | None) -> BidDocument:
    """Store the file as a document, then (with a model) propose its type and, for a call, its speakers' sides."""
    doc = await asyncio.to_thread(intake.add_document, bid, data, file_name)
    if small is not None:
        doc = await propose_by_model(bid, doc, data, client=small)
    await suggest(bid, doc.no, small)
    return bid.document(doc.no)


async def lines(bid: Bid, no: int, limit: int) -> tuple[list[Rec], int]:
    """The lines of a call in order, each with who speaks it ("" for a line no one speaks), and how many there are."""
    d = bid.document(no)
    if not playbooks.load(d.playbook).spoken:
        raise Refused("only a call transcript has lines with speakers")
    tagged = tag(await asyncio.to_thread(read_bytes, bid.data(d), d.file_name, d.doc_id))
    voices = d.voices or {}
    units = list(tagged.anchors.values())
    return [{"id": u.id, "text": u.text, "speaker": voices.get(u.id, "")} for u in units[:limit]], len(units)


__all__ = ["add_file", "lines", "propose_by_model", "suggest"]
