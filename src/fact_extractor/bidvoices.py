"""TEMPORARY. Reading the speakers of a call into a bid: the glue between `extract.speakers` (the two model
calls) and `Bid` (where the answers are kept). Phase 3 moves it into `bid/`."""

from __future__ import annotations

import asyncio
import dataclasses

from .extract import speakers
from .llm import LLMClient
from .tagging import to_tagged


async def read_voices(bid, no: int, client: LLMClient) -> dict | None:
    """Find who speaks each line of document `no` and keep it on the document (`Bid.set_voices`), which
    proposes the speakers. The document entry afterwards, or None when the model did not answer."""
    d = bid.document(no)
    tagged = await asyncio.to_thread(bid.read, d)
    voices = await speakers.find_voices(to_tagged(tagged), client)
    if voices is None:
        return None
    return bid.set_voices(no, voices)


async def suggest(bid, no: int, client: LLMClient) -> dict | None:
    """Ask the model about the speakers of document `no` and keep its answer on the document
    (`Bid.set_speaker_model`). The document entry afterwards, or None when the model did not answer."""
    d = bid.document(no)
    info = bid.call_info(d)
    if not info["speakers"]:
        return None
    tagged = await asyncio.to_thread(bid.read, d)
    voices = d.get("voices") or {}
    units = [dataclasses.replace(a, speaker=voices.get(a.id, "")) for a in tagged.anchors.values()]
    answer = await speakers.by_model(info, speakers.opening_text(units), bid.speakers_context(no), client=client)
    if answer is None:
        return None
    return bid.set_speaker_model(no, answer)
