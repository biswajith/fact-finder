"""Checking a bid against the company's rules again: the one sequence the Conflicts page's "Check again" and the chat's
`check_company_rules` both run, so they cannot differ. It makes model calls (`policy.check_policy`), and only when the rules, the
statements or the wording changed since the stored answer."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from ..company import RuleBook
from ..domain.records import Rec
from ..llm import LLMClient
from ..store import read_json_or, write_json
from .build import build
from .manifest import Bid
from .policy import check_policy, is_stale


def stored_policy(bid: Bid) -> Rec:
    """The company-rules answer stored for the bid (`answers/policy.json`); empty when there is none."""
    found = read_json_or(bid.paths.policy, {})
    return found if isinstance(found, dict) else {}


def rules_changed(bid: Bid) -> bool:
    """Whether the company rules on now differ from the ones the bid was last checked against."""
    return is_stale(stored_policy(bid), RuleBook(bid.layout).view().rules)


@dataclass(frozen=True)
class Rechecked:
    asked: bool  # the model was asked again (false: the stored answer still held)
    stale_before: bool  # the rules had changed since the stored answer


async def check_again(bid: Bid, client: LLMClient) -> Rechecked:
    """Build the bid, ask the company-rules check over its facts, store the answer under the bid's lock and build again, so the
    company-rule conflicts are the answer's."""
    facts = await asyncio.to_thread(build, bid)
    rules = RuleBook(bid.layout).view().rules
    stored = stored_policy(bid)
    asked = await check_policy(facts, rules, client, stored=stored)
    with bid.lock:
        write_json(bid.paths.policy, asked)
    await asyncio.to_thread(build, bid)
    return Rechecked(asked=bool(asked.get("asked")), stale_before=is_stale(stored, rules))
