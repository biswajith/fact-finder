"""PICTURE: one model call per picture unit says what the picture is and what it shows (DECISIONS 1.15).

The answer is closed where it can be (the kind of picture, whether it carries information) and one line per piece
of information otherwise. Each line becomes a `reading` unit (`p4.f1.1`, `p4.f1.2`, ...) right after its picture,
so LABEL reads it like any other unit and a fact can come from a picture. A reading is the model's words, not the
document's: it is kept as `reading`, never as a sentence, and it is stored by the hash of the image and read once.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from ..domain.ids import prompt_hash
from ..domain.types import Json, UnitId
from ..domain.units import Document, Unit
from ..domain.usage import Usage
from ..llm.picture import PictureCall, PictureClient
from ..llm.retry import RetryPolicy, call_with_retry
from ..read.pictures import picture_image
from ..store.fs import read_json_or, write_json
from ..store.layout import Layout
from ..text.templates import fill, load, load_sections

# Change it when the prompt or the schema changes: a reading stored under another is not reused.
# pic-2: items set apart by space are separate items; no lines that only say where something sits.
# pic-3: a group keeps its items on its line, separated by semicolons (pic-2 listed every item alone and lost the
#        groups); a PDF picture is rendered at least 1600 px wide, so small print stays legible.
READ_VERSION = "pic-3"
PICTURE_EFFORT = "medium"
MAX_LINES = 80
CONTEXT_CHARS = 400
KINDS = ("diagram", "chart", "table", "plan_or_map", "screenshot", "photo", "logo_or_decoration", "signature", "other")

SYSTEM = load("fact_extractor.extract", "prompts/picture-system.md")

SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["kind", "carries_information", "title", "lines"],
    "properties": {
        "kind": {"type": "string", "enum": list(KINDS)},
        "carries_information": {"type": "boolean"},
        "title": {"type": "string", "description": "What the picture is, in a few words, from its own title when it has one."},
        "lines": {"type": "array", "items": {"type": "string"}},
    },
}


@dataclass(frozen=True)
class Reading:
    kind: str
    informative: bool
    title: str
    lines: tuple[str, ...]


@dataclass
class PictureReport:
    """What happened to a document's pictures: how many were read now, reused, unreadable, or failed."""

    pictures: int = 0
    read: int = 0
    reused: int = 0
    unreadable: int = 0  # the image could not be taken from the file
    failed: list[str] = field(default_factory=list)  # "<unit id>: <error>"
    input_tokens: int = 0
    output_tokens: int = 0


def parse_reading(text: str) -> Reading | None:
    """The reading in a JSON answer; None when it is not one."""
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS or not isinstance(raw.get("carries_information"), bool):
        return None
    lines = raw.get("lines")
    kept = [" ".join(x.split()) for x in lines if isinstance(x, str)] if isinstance(lines, list) else []
    informative = bool(raw["carries_information"])
    return Reading(str(raw["kind"]), informative, " ".join(str(raw.get("title", "")).split()),
                   tuple(x for x in kept if x)[:MAX_LINES] if informative else ())


def _as_json(r: Reading) -> dict[str, Json]:
    lines: list[Json] = list(r.lines)
    return {"kind": r.kind, "carries_information": r.informative, "title": r.title, "lines": lines}


def picture_label(r: Reading) -> str:
    """The text of a read picture unit: its kind and title, `(picture, diagram: Scope of work)`."""
    what = r.kind.replace("_", " ")
    return f"(picture, {what}: {r.title})" if r.title else f"(picture, {what})"


_LABEL = re.compile(r"^\(picture, ([a-z ]+?)(?:: (.*))?\)$", re.S)


def label_parts(text: str) -> tuple[str, str] | None:
    """The kind and title of a read picture unit's text (`picture_label` turned back); None for one not read."""
    m = _LABEL.match(text)
    return (m.group(1).replace(" ", "_"), m.group(2) or "") if m else None


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", text.lower())) + " "


def telling(lines: Sequence[str]) -> list[str]:
    """The lines that say something of their own. A line whose words all stand, in order, inside another line of the
    reading (a diagram's box, `Suppliers`, beside `Suppliers send inputs to ...`) adds nothing and would become a fact
    of one word; of two lines with the same words, the first is kept."""
    words = [_words(x) for x in lines]
    return [x for i, x in enumerate(lines)
            if not any(j != i and words[i] in w and (words[i] != w or j < i) for j, w in enumerate(words))]


def reading_units(u: Unit, r: Reading) -> list[Unit]:
    """The picture unit with its new text, then one `reading` unit for each line that tells something, under the
    picture's ID. The stored reading keeps every line: which ones tell something is decided here, in code."""
    lines = [Unit(UnitId(f"{u.id}.{n}"), "reading", line, u.page, u.page_label, u.section, u.bbox)
             for n, line in enumerate(telling(r.lines), start=1)]
    return [replace(u, text=picture_label(r)), *lines]


def _near(units: Sequence[Unit], i: int, step: int) -> str:
    """The text of the nearest text unit before (step -1) or after (step 1) unit `i`."""
    j = i + step
    while 0 <= j < len(units) and units[j].kind in ("picture", "reading"):
        j += step
    return units[j].text[:CONTEXT_CHARS] if 0 <= j < len(units) else ""


_TASK = load_sections("fact_extractor.extract", "prompts/picture-task.md",
                      names=("OPENING", "IN_SECTION", "NO_SECTION", "ALT", "BEFORE", "AFTER"),
                      slots={"OPENING": ("page", "where"), "IN_SECTION": ("section",), "ALT": ("alt",),
                             "BEFORE": ("text",), "AFTER": ("text",)})


def task_for(units: Sequence[Unit], i: int) -> str:
    """What is sent with the picture: where it is, and the text around it."""
    u = units[i]
    where = fill(_TASK["IN_SECTION"], section=u.section) if u.section else _TASK["NO_SECTION"]
    parts = [fill(_TASK["OPENING"], page=u.page_label or str(u.page), where=where)]
    if u.text.startswith("(picture: "):  # the alt text the file gives (domain/units.py picture_text)
        parts.append(fill(_TASK["ALT"], alt=u.text.removeprefix("(picture: ").removesuffix(")")))
    for key, text in (("BEFORE", _near(units, i, -1)), ("AFTER", _near(units, i, 1))):
        if text:
            parts.append(fill(_TASK[key], text=text))
    return "\n".join(parts)


def _images(units: Sequence[Unit], at: Sequence[int], data: bytes, *, name: str) -> list[tuple[bytes, str] | None]:
    """The image of each picture unit at `at`; None for one that cannot be taken or decoded (it is unreadable, not a
    failed document)."""
    out: list[tuple[bytes, str] | None] = []
    for i in at:
        try:
            out.append(picture_image(data, name, units[i]))
        except Exception:
            out.append(None)
    return out


def reading_prompt() -> str:
    """Which wording a reading was asked with: the system prompt, the task for a stand-in picture, and the schema. Kept in
    the stored reading; the reading is still found by `READ_VERSION` and the image's hash."""
    stand_in = [Unit(UnitId("p1.f1"), "picture", "(picture)", 1, "1", "")]
    return prompt_hash(SYSTEM, task_for(stand_in, 0), json.dumps(SCHEMA))


_NO_LIMIT = 1e9  # the client's own timeout (120 s) times a call; the policy's must not cut it shorter


class PictureReader:
    """Reads the pictures of a document with a model, and keeps every reading by the hash of its image."""

    def __init__(self, client: PictureClient, layout: Layout, *, concurrency: int = 8,
                 policy: RetryPolicy = RetryPolicy(timeout=_NO_LIMIT)) -> None:
        self.client, self.layout = client, layout
        self._gate = asyncio.Semaphore(concurrency)
        self._policy = policy

    async def read(self, doc: Document, data: bytes, name: str) -> tuple[Document, PictureReport]:
        """`doc` with each picture it can read followed by its reading units; a picture it cannot read stays as it was."""
        report = PictureReport(pictures=sum(u.kind == "picture" for u in doc.units))
        at = [i for i, u in enumerate(doc.units) if u.kind == "picture"]
        # Rendering is slow, blocking work: it runs off the event loop, all of it before any model call, so the calls
        # start in the document's order.
        images = await asyncio.to_thread(_images, doc.units, at, data, name=name)
        readings = await asyncio.gather(*(self._one(doc.units, i, image=image, report=report) for i, image in zip(at, images)))
        found = {r[0]: r[1] for r in readings if r is not None}
        units: list[Unit] = []
        for u in doc.units:
            units.extend(reading_units(u, found[u.id]) if u.id in found else [u])
        return replace(doc, units=tuple(units)), report

    async def _one(self, units: Sequence[Unit], i: int, *, image: tuple[bytes, str] | None,
                   report: PictureReport) -> tuple[UnitId, Reading] | None:
        u = units[i]
        if image is None:
            report.unreadable += 1
            return None
        path = self.layout.picture_reading(READ_VERSION, hashlib.sha256(image[0]).hexdigest())
        stored = read_json_or(path, None)
        if (kept := parse_reading(json.dumps(stored))) is not None:
            report.reused += 1
            return u.id, kept
        got = await self._ask(PictureCall(image[0], image[1], SYSTEM, task_for(units, i), SCHEMA, PICTURE_EFFORT), u, report)
        if got is not None:
            write_json(path, {**_as_json(got), "prompt": reading_prompt()})
            report.read += 1
            return u.id, got
        return None

    async def _ask(self, call: PictureCall, u: Unit, report: PictureReport) -> Reading | None:
        async def attempt() -> tuple[str, Usage]:
            async with self._gate:  # the slot is held for one call, never across a backoff
                return await self.client.read(call)

        try:
            text, usage = (await call_with_retry(attempt, self._policy)).value
        except Exception as e:  # one picture that fails does not stop the document: it stays unread
            report.failed.append(f"{u.id}: {type(e).__name__}: {e}"[:300])
            return None
        report.input_tokens += usage.input_tokens
        report.output_tokens += usage.output_tokens
        reading = parse_reading(text)
        if reading is None:
            report.failed.append(f"{u.id}: the answer is not a reading")
        return reading
