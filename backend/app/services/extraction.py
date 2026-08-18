"""Text extraction and normalization.

Extracts plain text from supported document types, preserving page numbers where
the format provides them (PDF). Output is normalized (consistent newlines,
collapsed runs of blank lines / trailing spaces) so chunking is stable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import fitz  # PyMuPDF
from docx import Document as DocxDocument

from app.core.logging import get_logger

logger = get_logger("ninenine.extraction")

# File extensions we accept (lowercase, no dot).
SUPPORTED_EXTENSIONS = {"pdf", "docx", "txt"}

_MULTISPACE = re.compile(r"[ \t]+")
_MULTINEWLINE = re.compile(r"\n{3,}")


class ExtractionError(Exception):
    """Raised when a document's text cannot be extracted."""


@dataclass
class ExtractedPage:
    page_number: int | None  # 1-based where known, else None
    text: str


@dataclass
class ExtractionResult:
    pages: list[ExtractedPage]

    @property
    def total_chars(self) -> int:
        return sum(len(p.text) for p in self.pages)

    @property
    def is_empty(self) -> bool:
        return all(not p.text.strip() for p in self.pages)


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MULTISPACE.sub(" ", text)
    # Trim trailing spaces on each line, then collapse 3+ blank lines.
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = _MULTINEWLINE.sub("\n\n", text)
    return text.strip()


def extract_document(path: str, extension: str) -> ExtractionResult:
    """Extract normalized text from a file, dispatching on extension."""
    ext = extension.lower().lstrip(".")
    if ext not in SUPPORTED_EXTENSIONS:
        raise ExtractionError(f"Unsupported file type: {ext!r}")

    try:
        if ext == "pdf":
            pages = _extract_pdf(path)
        elif ext == "docx":
            pages = _extract_docx(path)
        else:  # txt
            pages = _extract_txt(path)
    except ExtractionError:
        raise
    except Exception as exc:  # noqa: BLE001 - normalize any parser failure
        logger.error("Extraction failed for %s: %s", ext, type(exc).__name__)
        raise ExtractionError("Could not read the document's contents.") from exc

    normalized = [
        ExtractedPage(page_number=p.page_number, text=_normalize(p.text)) for p in pages
    ]
    result = ExtractionResult(pages=normalized)
    if result.is_empty:
        raise ExtractionError("No extractable text was found in the document.")
    return result


def _extract_pdf(path: str) -> list[ExtractedPage]:
    pages: list[ExtractedPage] = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc):
            pages.append(
                ExtractedPage(page_number=index + 1, text=page.get_text("text"))
            )
    return pages


def _extract_docx(path: str) -> list[ExtractedPage]:
    docx = DocxDocument(path)
    text = "\n".join(paragraph.text for paragraph in docx.paragraphs)
    # DOCX has no reliable page boundaries; represent as a single page.
    return [ExtractedPage(page_number=None, text=text)]


def _extract_txt(path: str) -> list[ExtractedPage]:
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="replace")
    return [ExtractedPage(page_number=None, text=text)]
