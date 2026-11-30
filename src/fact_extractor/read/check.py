"""Is an uploaded file readable as the kind of file its name says? Checked before it is stored."""

from __future__ import annotations

import io
from pathlib import Path

UNREADABLE = "the file could not be read"


def _check_pdf(data: bytes) -> None:
    from . import mupdf  # imported here: PyMuPDF loads only when a PDF is checked

    if not data.startswith(b"%PDF"):
        raise ValueError("the file is not a PDF")
    if mupdf.page_count(data) == 0:
        raise ValueError("the file is not a readable PDF")


def _check_xlsx(data: bytes) -> None:
    from openpyxl import load_workbook

    load_workbook(io.BytesIO(data), read_only=True).close()


def _check_docx(data: bytes) -> None:
    from docx import Document

    Document(io.BytesIO(data))


def _check_text(data: bytes) -> None:
    if not data.decode("utf-8-sig").strip():
        raise ValueError(UNREADABLE)


def check_upload(name: str, data: bytes) -> None:
    """Raise ValueError (with a message for the user) unless `data` can be read as the kind of file `name` says."""
    ext = Path(name.replace("\\", "/")).suffix.lower()
    if ext == ".pdf":
        _check_pdf(data)
        return
    try:
        {".xlsx": _check_xlsx, ".docx": _check_docx}.get(ext, _check_text)(data)
    except UnicodeDecodeError as e:
        raise ValueError(UNREADABLE) from e
    except ValueError:
        raise
    except Exception as e:  # a library's own error for a damaged file
        raise ValueError(UNREADABLE) from e


__all__ = ["check_upload"]
