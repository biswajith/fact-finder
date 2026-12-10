"""What every route needs: the services, the bid named in the path (checked before it makes a path), its ledger."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import Depends, Request

from ..bid.manifest import Bid, BidDocument
from ..ledger import Ledger, NotFound
from ..settings import Settings
from .services import Services

BID_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}$")


def services_of(request: Request) -> Services:
    found = request.app.state.services
    if not isinstance(found, Services):
        raise RuntimeError("the app has no services")
    return found


def settings_of(request: Request) -> Settings:
    found = request.app.state.settings
    if not isinstance(found, Settings):
        raise RuntimeError("the app has no settings")
    return found


Svc = Annotated[Services, Depends(services_of)]
Config = Annotated[Settings, Depends(settings_of)]


def bid_of(bid: str, svc: Svc) -> Bid:
    """The bid, or a 404. The ID is checked before it is used to make a path."""
    if not BID_ID.match(bid or ""):
        raise NotFound("no such bid")
    found = Bid(svc.layout, bid)
    if not found.exists():
        raise NotFound("no such bid")
    return found


BidDep = Annotated[Bid, Depends(bid_of)]


def ledger_of(found: BidDep, svc: Svc) -> Ledger:
    return svc.ledgers.of(found)


LedgerDep = Annotated[Ledger, Depends(ledger_of)]


def being_read(svc: Services, bid: Bid) -> bool:
    """A reading job of the bid is running, or one of its documents is still extracting."""
    return svc.jobs.running(bid.bid_id) or any(d.status == "extracting" for d in bid.manifest().documents)


def find(bid: Bid, no: int) -> BidDocument:
    """The bid's document numbered `no`, or a 404."""
    try:
        return bid.document(no)
    except KeyError as e:
        raise NotFound(str(e.args[0]) if e.args else "no such document") from e
