"""The FastAPI app: one router for each area, the services they use, and the error handlers. No logic of its own."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from ..settings import Settings
from . import (arrangement, bids, briefing, cards, changes, chat, company, conflicts, dev, documents, errors, exhibits, facts, home_chat, jobs, matrix, outlines, overview, pages, policy,
                relations, static, values)
from .local_only import LocalOnly
from .services import Services
from .wire import Refusal

ROUTERS: tuple[APIRouter, ...] = (
    bids.router, briefing.router, documents.router, jobs.router, facts.router, matrix.router, conflicts.router, values.router, changes.router,
    relations.router, overview.router, cards.router, pages.router, exhibits.router, chat.router, home_chat.router, arrangement.router, outlines.router, company.router, policy.router, dev.router,
    static.router,  # last: its catch-all must not win over an API route
)


def create_app(settings: Settings, services: Services) -> FastAPI:
    """Build the app over `services` (the real ones, or scripted ones in a test)."""
    app = FastAPI(title="fact-extractor", docs_url=None, redoc_url=None,
                  responses={"4XX": {"model": Refusal, "description": "Refused: the reason is in `detail`"}})
    app.add_middleware(LocalOnly)
    app.state.settings = settings
    app.state.services = services
    errors.install(app)
    for router in ROUTERS:
        app.include_router(router)
    return app
