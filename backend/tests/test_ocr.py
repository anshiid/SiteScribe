import os

import pymupdf
import pytest

from app.core.config import settings
from app.services.ingestion import extractors
from app.services.ingestion.extractors import ExtractionError, extract
from app.services.ingestion.ocr import OcrUnavailable
from app.services.ingestion.ocr import ocr_image as real_ocr_image


def make_text_pdf(path, pages=1, size=24):
    doc = pymupdf.open()
    for number in range(pages):
        page = doc.new_page()
        page.insert_text((72, 120), f"Page {number + 1}: steel delivery on 7 December", fontsize=size)
    doc.save(path)


def make_scan(path, pages=1):
    source = path.parent / "source.pdf"
    make_text_pdf(source, pages)
    original = pymupdf.open(source)
    scan = pymupdf.open()
    for page in original:
        pix = page.get_pixmap(dpi=150)
        new_page = scan.new_page(width=page.rect.width, height=page.rect.height)
        new_page.insert_image(new_page.rect, pixmap=pix)
    scan.save(path)


def test_scanned_pdf_uses_ocr(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    make_scan(path, pages=2)
    shapes = []

    def fake(image):
        shapes.append(image.shape)
        return f"OCR text {len(shapes)}"

    monkeypatch.setattr(extractors, "ocr_image", fake)
    result = extract(path, "pdf")
    assert result.page_count == 2
    assert result.ocr_pages == 2
    assert result.pages == [(1, "OCR text 1"), (2, "OCR text 2")]
    assert len(shapes[0]) == 3 and shapes[0][2] == 3


def test_text_pdf_does_not_use_ocr(tmp_path, monkeypatch):
    path = tmp_path / "text.pdf"
    make_text_pdf(path, pages=2)

    def boom(image):
        raise AssertionError("OCR must not run for pages that have text")

    monkeypatch.setattr(extractors, "ocr_image", boom)
    result = extract(path, "pdf")
    assert result.ocr_pages == 0
    assert [number for number, _ in result.pages] == [1, 2]


def test_ocr_can_be_disabled(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    make_scan(path)
    monkeypatch.setattr(settings, "ocr_enabled", False)
    monkeypatch.setattr(extractors, "ocr_image", lambda image: "should not appear")
    result = extract(path, "pdf")
    assert result.pages == []
    assert result.ocr_pages == 0


def test_ocr_failure_falls_back_to_no_text(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    make_scan(path)

    def unavailable(image):
        raise OcrUnavailable("no engine")

    monkeypatch.setattr(extractors, "ocr_image", unavailable)
    result = extract(path, "pdf")
    assert result.pages == []
    assert result.ocr_pages == 0


def test_scan_over_ocr_page_limit_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    make_scan(path, pages=2)
    monkeypatch.setattr(settings, "ocr_max_pages", 1)
    monkeypatch.setattr(extractors, "ocr_image", lambda image: "text")
    with pytest.raises(ExtractionError, match="limited"):
        extract(path, "pdf")


@pytest.mark.skipif(os.environ.get("RUN_OCR_TESTS") != "1", reason="set RUN_OCR_TESTS=1 to run the real OCR engine")
def test_real_ocr_reads_scanned_text(tmp_path, monkeypatch):
    monkeypatch.setattr(extractors, "ocr_image", real_ocr_image)
    path = tmp_path / "scan.pdf"
    make_scan(path)
    result = extract(path, "pdf")
    assert result.ocr_pages == 1
    assert "steel" in result.pages[0][1].lower()
