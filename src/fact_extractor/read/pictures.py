"""A picture unit's image, taken again from the original file (DECISIONS 1.15): a Word picture is its part in the
file (`Unit.ref`), a PDF picture is its box on its page, rendered. Nothing is copied when a document is read."""

from __future__ import annotations

import io
import zipfile
from pathlib import PurePosixPath

from ..domain.units import Unit
from .files import form_of

MAX_PICTURE_BYTES = 15_000_000  # a larger image is left unread
MIN_RENDER_PIXELS = 1600  # a PDF picture is rendered at least this wide, so its small print stays legible
MAX_ZOOM = 4.0
_TAKEN = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def _word_image(data: bytes, ref: str) -> tuple[bytes, str] | None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            image = z.read(ref)
    except (KeyError, zipfile.BadZipFile):
        return None
    mime = _TAKEN.get(PurePosixPath(ref).suffix.lower())
    if mime:
        return image, mime
    from . import mupdf

    png = mupdf.to_png(image)
    return (png, "image/png") if png else None


def picture_image(data: bytes, name: str, unit: Unit) -> tuple[bytes, str] | None:
    """The image of a picture unit of the file `data` (named `name`), with its MIME type; None when it cannot be taken
    (not a picture, a part that is gone, a format no model reads, or too large)."""
    if unit.kind != "picture":
        return None
    form = form_of(name, data)
    if form == "word" and unit.ref:
        got = _word_image(data, unit.ref)
    elif form == "pdf" and unit.bbox is not None:
        from . import mupdf

        width = max(unit.bbox[2] - unit.bbox[0], 1.0)
        zoom = min(MAX_ZOOM, max(2.0, MIN_RENDER_PIXELS / width))
        got = mupdf.render_box(data, unit.page, unit.bbox, zoom=zoom), "image/png"
    else:
        got = None
    return got if got is not None and len(got[0]) <= MAX_PICTURE_BYTES else None
