"""Chunking service.

Splits normalized document text into overlapping chunks suitable for embedding
and retrieval. Design choices:

- Character-based windows with a configurable size and overlap. Character windows
  are language-agnostic and dependency-free; a token-precise splitter can replace
  this later behind the same interface without touching callers.
- Overlap preserves context across chunk boundaries so a fact split across a seam
  is still retrievable.
- The window end snaps back to a nearby newline/space boundary to avoid cutting
  mid-word/mid-sentence, improving embedding quality.
- Each chunk records its char offsets and best-effort page number, which future
  citation generation and the 3D knowledge map depend on.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

from app.services.extraction import ExtractionResult

_PAGE_SEPARATOR = "\n\n"
# How far back from the hard window end we are willing to snap to a boundary.
_SNAP_LOOKBACK = 200


@dataclass
class Chunk:
    chunk_index: int
    content: str
    page_number: int | None
    char_start: int
    char_end: int
    token_estimate: int


class ChunkingService:
    def __init__(self, *, chunk_size: int, chunk_overlap: int) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and < chunk_size")
        self._size = chunk_size
        self._overlap = chunk_overlap

    def chunk(self, extraction: ExtractionResult) -> list[Chunk]:
        combined, page_starts, page_numbers = self._combine_pages(extraction)
        chunks: list[Chunk] = []
        n = len(combined)
        pos = 0
        index = 0

        while pos < n:
            end = min(pos + self._size, n)
            if end < n:
                end = self._snap_boundary(combined, pos, end)

            content = combined[pos:end].strip()
            if content:
                chunks.append(
                    Chunk(
                        chunk_index=index,
                        content=content,
                        page_number=self._page_for(pos, page_starts, page_numbers),
                        char_start=pos,
                        char_end=end,
                        token_estimate=max(1, round(len(content) / 4)),
                    )
                )
                index += 1

            if end >= n:
                break
            next_pos = end - self._overlap
            # Guarantee forward progress even with pathological boundaries.
            pos = next_pos if next_pos > pos else end

        return chunks

    def _snap_boundary(self, text: str, start: int, end: int) -> int:
        """Move `end` back to the last newline/space within the lookback window."""
        floor = max(start + 1, end - _SNAP_LOOKBACK)
        newline = text.rfind("\n", floor, end)
        if newline != -1:
            return newline + 1
        space = text.rfind(" ", floor, end)
        if space != -1:
            return space + 1
        return end

    @staticmethod
    def _combine_pages(
        extraction: ExtractionResult,
    ) -> tuple[str, list[int], list[int | None]]:
        """Join pages into one string, tracking each page's start offset."""
        combined = ""
        page_starts: list[int] = []
        page_numbers: list[int | None] = []
        for i, page in enumerate(extraction.pages):
            if i > 0:
                combined += _PAGE_SEPARATOR
            page_starts.append(len(combined))
            page_numbers.append(page.page_number)
            combined += page.text
        return combined, page_starts, page_numbers

    @staticmethod
    def _page_for(
        offset: int, page_starts: list[int], page_numbers: list[int | None]
    ) -> int | None:
        """Return the page number whose span contains `offset`."""
        if not page_starts:
            return None
        # Rightmost page whose start is <= offset.
        idx = bisect.bisect_right(page_starts, offset) - 1
        idx = max(0, idx)
        return page_numbers[idx]
