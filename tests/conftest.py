from __future__ import annotations

from typing import Callable

import pytest

from fact_extractor.llm import Request, Scripted, purpose_of
from fact_extractor.read import Heading, Page, Paragraph, Table, cut_pages, tag


def sample_pages() -> list[Page]:
    return [
        Page(1, "i", [
            Heading("1. Introduction"),
            Paragraph.of(
                "The City of Springfield seeks proposals for a records management system. "
                "Questions must be sent by email to jane.doe@springfield.gov."
            ),
            Heading("2. Schedule"),
            Paragraph.of(
                "Proposals are due March 3, 2027 at 5:00 PM Eastern. "
                "A pre-bid meeting will be held on February 10, 2027."
            ),
        ]),
        Page(2, "1", [
            Heading("3. Requirements"),
            Paragraph.of(
                "The system shall support 500 concurrent users. The vendor must provide 24/7 support. "
                "Data must be retained for 7 years."
            ),
            Table(["Item", "Requirement", "Mandatory"], [["Support hours", "24/7", "Yes"], ["Uptime", "99.9%", "Yes"]]),
        ]),
        Page(3, "2", [
            Heading("4. Submission"),
            Paragraph.of("Proposals shall not exceed 50 pages. Proposals are due March 5, 2027."),
        ]),
    ]


@pytest.fixture
def doc():
    return tag(cut_pages("rfp-001", sample_pages()))


Handler = Callable[[Request], "str | Exception"]


class ScriptedClient(Scripted):
    """Fake model: a handler maps each request to output text or an exception (`llm.Scripted` with a default reply)."""

    def __init__(self, handler: Handler, chunk: int = 7) -> None:
        super().__init__(default=handler, chunk=chunk)
        self.handler = handler


def task_name(req: Request) -> str:
    return purpose_of(req)


_NAME = r"[A-Z][\w.'-]+(?: [A-Z][\w.'-]+)+|\+[\d -]+\d"  # two capitalised words, or a phone number


def who_answer(req: Request) -> str:
    """A stand-in for the model's WHO answer: a line says who speaks it when it starts `Name:`
    (after an optional `[hh:mm:ss]`) with a full name or a phone number, and a line that starts no turn
    carries on the turn above. Lines before the first turn are no one's."""
    import re

    lines = req.document.split("\nLINES\n", 1)[1].splitlines()
    before = req.document.split("THE LINES JUST BEFORE (do not answer for these)\n", 1)
    last = "-"
    for ln in (before[1].split("\n\nLINES\n", 1)[0].splitlines() if len(before) > 1 else []):
        m = re.match(rf"^\[[^\]]+\] (?:\[[\d:]+\]\s*)?({_NAME}):\s", ln)
        last = m.group(1) if m else last
    out = []
    for ln in lines:
        i, _, text = ln.partition("] ")
        m = re.match(rf"^(?:\[[\d:]+\]\s*)?({_NAME}):\s", text)
        if m:
            last = m.group(1).strip()
        out.append(f"{i.lstrip('[')}|{last}")
    return "\n".join(out) + f"\nEND|{len(out)}\n"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """No test sees the developer's environment: every variable Settings reads (FACT_EXTRACTOR_*, OPENAI_API_KEY,
    ANTHROPIC_API_KEY) is removed, and the CLI's default `.env` is not read. A test that wants a value sets it; `load_env` with
    an explicit path still reads that file. The chat's compose call is off unless a test turns it on."""
    import os

    from fact_extractor import cli
    from fact_extractor.settings import PROVIDER_KEYS, apply_dotenv

    for name in [n for n in os.environ if n.startswith("FACT_EXTRACTOR_")] + list(PROVIDER_KEYS.values()):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT", "off")
    monkeypatch.setattr(cli, "load_env", lambda path=".env": None if path == ".env" else apply_dotenv(path))


# --- the API tests (tests/api, built by tests/apikit.py) ---------------------------------------------------------------------


@pytest.fixture
def root(tmp_path):
    from apikit import bid_with_pdf

    bid_with_pdf(tmp_path)
    return tmp_path / "runs"


@pytest.fixture
def renderer():
    from apikit import FakeRenderer

    return FakeRenderer()


@pytest.fixture
def app(root, renderer):
    from apikit import create_app, make_services, settings_for

    return create_app(settings_for(root), make_services(root, renderer=renderer))


@pytest.fixture
async def c(app):
    from apikit import client

    async with client(app) as c:
        yield c
