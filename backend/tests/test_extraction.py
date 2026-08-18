"""Unit tests for text extraction across PDF, DOCX, and TXT (bytes-based)."""

from __future__ import annotations

import io

import fitz  # PyMuPDF
import pytest
from app.services.extraction import ExtractionError, extract_document
from docx import Document as DocxDocument


def test_extract_txt() -> None:
    data = b"Refunds are accepted within 30 days."
    result = extract_document(data, "txt")
    assert "Refunds are accepted within 30 days." in result.pages[0].text
    assert result.total_chars > 0


def test_extract_docx() -> None:
    doc = DocxDocument()
    doc.add_paragraph("Warranty covers manufacturing defects.")
    doc.add_paragraph("Shipping is free over 999 rupees.")
    buffer = io.BytesIO()
    doc.save(buffer)

    result = extract_document(buffer.getvalue(), "docx")
    text = result.pages[0].text
    assert "Warranty covers manufacturing defects." in text
    assert "Shipping is free" in text


def test_extract_pdf_has_page_numbers() -> None:
    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), "Page one: product overview.")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Page two: troubleshooting steps.")
    data = doc.tobytes()
    doc.close()

    result = extract_document(data, "pdf")
    assert len(result.pages) == 2
    assert result.pages[0].page_number == 1
    assert result.pages[1].page_number == 2
    assert "product overview" in result.pages[0].text


def test_empty_text_raises() -> None:
    with pytest.raises(ExtractionError):
        extract_document(b"   \n\n   ", "txt")


def test_unsupported_extension_raises() -> None:
    with pytest.raises(ExtractionError):
        extract_document(b"a,b,c", "csv")
