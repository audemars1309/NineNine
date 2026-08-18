"""Unit tests for the chunking service."""

from __future__ import annotations

import pytest
from app.services.chunking import ChunkingService
from app.services.extraction import ExtractedPage, ExtractionResult


def _result(*pages: tuple[int | None, str]) -> ExtractionResult:
    return ExtractionResult(
        pages=[ExtractedPage(page_number=pn, text=txt) for pn, txt in pages]
    )


def test_short_text_becomes_single_chunk() -> None:
    service = ChunkingService(chunk_size=1000, chunk_overlap=100)
    chunks = service.chunk(_result((None, "A short document.")))
    assert len(chunks) == 1
    assert chunks[0].content == "A short document."
    assert chunks[0].chunk_index == 0
    assert chunks[0].char_start == 0


def test_long_text_splits_with_overlap_and_monotonic_offsets() -> None:
    text = " ".join(f"word{i}" for i in range(500))  # well over one chunk
    service = ChunkingService(chunk_size=200, chunk_overlap=40)
    chunks = service.chunk(_result((None, text)))

    assert len(chunks) > 1
    # Indices are sequential.
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    # Offsets advance and overlap (each start is before the previous end).
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        assert nxt.char_start < prev.char_end
        assert nxt.char_start > prev.char_start
    # No chunk materially exceeds the configured size.
    assert all(len(c.content) <= 200 for c in chunks)


def test_page_numbers_are_assigned_from_source_pages() -> None:
    service = ChunkingService(chunk_size=50, chunk_overlap=10)
    page_one = "Alpha " * 20
    page_two = "Bravo " * 20
    chunks = service.chunk(_result((1, page_one.strip()), (2, page_two.strip())))

    pages_seen = {c.page_number for c in chunks}
    assert pages_seen == {1, 2}
    # First chunk originates on page 1.
    assert chunks[0].page_number == 1


def test_invalid_configuration_rejected() -> None:
    with pytest.raises(ValueError):
        ChunkingService(chunk_size=0, chunk_overlap=0)
    with pytest.raises(ValueError):
        ChunkingService(chunk_size=100, chunk_overlap=100)  # overlap >= size


def test_token_estimate_is_positive() -> None:
    service = ChunkingService(chunk_size=1000, chunk_overlap=0)
    chunks = service.chunk(_result((None, "Some content here.")))
    assert chunks[0].token_estimate >= 1
