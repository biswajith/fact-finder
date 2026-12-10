"""Starting the server: on this machine only (127.0.0.1), with the real services."""

from __future__ import annotations

from fastapi import FastAPI

from ..chat.card_runner import log_to_stderr
from ..settings import Settings
from .app import create_app
from .services import real_services

HOST = "127.0.0.1"


def dev_app() -> FastAPI:
    """The app for `serve(reload=True)`: uvicorn imports it again in a new process after every code change, so everything it
    needs comes from the environment (`Settings.load`)."""
    settings = Settings.load()
    log_to_stderr()
    return create_app(settings, real_services(settings))


def serve(settings: Settings, port: int, *, reload: bool = False) -> None:
    """Serve the app. With `reload` the server restarts whenever a Python file of the package changes (development only: a
    restart stops a running job)."""
    import uvicorn

    log_to_stderr()  # the card runner's `card bid= card= reason= state=` lines
    if reload:
        from pathlib import Path

        uvicorn.run("fact_extractor.api.serve:dev_app", factory=True, host=HOST, port=port, log_level="warning", reload=True,
                    reload_dirs=[str(Path(__file__).resolve().parents[1])])
        return
    uvicorn.run(create_app(settings, real_services(settings)), host=HOST, port=port, log_level="warning")
