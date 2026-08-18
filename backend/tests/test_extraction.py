"""Unit tests for text extraction across PDF, DOCX, and TXT."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF
import pytest
from app.services.extraction import ExtractionError, extract_document
from docx import Document as DocxDocument


def test_extract_txt(tmp_path: Path) -> None:
    path = tmp_path / "note.txt"
    path.write_text("Refunds are accepted within 30 days.", encoding="utf-8")
    result = extract_document(str(path), "txt")
    assert "Refunds are accepted within 30 days." in result.pages[0].text
    assert result.total_chars > 0


def test_extract_docx(tmp_path: Path) -> None:
    path = tmp_path / "policy.docx"
    doc = DocxDocument()
    doc.add_paragraph("Warranty covers manufacturing defects.")
    doc.add_paragraph("Shipping is free over 999 rupees.")
    doc.save(str(path))

    result = extract_document(str(path), "docx")
    text = result.pages[0].text
    assert "Warranty covers manufacturing defects." in text
    assert "Shipping is free" in text


def test_extract_pdf_has_page_numbers(tmp_path: Path) -> None:
    path = tmp_path / "manual.pdf"
    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), "Page one: product overview.")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Page two: troubleshooting steps.")
    doc.save(str(path))
    doc.close()

    result = extract_document(str(path), "pdf")
    assert len(result.pages) == 2
    assert result.pages[0].page_number == 1
    assert result.pages[1].page_number == 2
    assert "product overview" in result.pages[0].text


def test_empty_text_raises(tmp_path: Path) -> None:
    path = tmp_path / "blank.txt"
    path.write_text("   \n\n   ", encoding="utf-8")
    with pytest.raises(ExtractionError):
        extract_document(str(path), "txt")


def test_unsupported_extension_raises(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    path.write_text("a,b,c", encoding="utf-8")
    with pytest.raises(ExtractionError):
        extract_document(str(path), "csv")
