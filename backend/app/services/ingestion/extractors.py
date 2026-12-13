import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pymupdf
from docx import Document as DocxDocument

from app.core.config import settings
from app.services.ingestion.ocr import OcrUnavailable, ocr_image
from app.services.ingestion.transcribe import (
    TranscriptionError,
    group_segments,
    transcribe,
)

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 500


class ExtractionError(Exception):
    """A problem with the document that we can explain to the user."""


@dataclass
class Extracted:
    pages: list[tuple[int | None, str]]
    page_count: int | None
    ocr_pages: int = 0


def _ocr_page(page: pymupdf.Page) -> str:
    pix = page.get_pixmap(dpi=settings.ocr_dpi, colorspace=pymupdf.csRGB, alpha=False)
    rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    return ocr_image(np.ascontiguousarray(rgb[:, :, ::-1]))


def _extract_pdf(path: Path) -> Extracted:
    pages: list[tuple[int | None, str]] = []
    ocr_pages = 0
    try:
        with pymupdf.open(path) as pdf:
            if pdf.needs_pass:
                raise ExtractionError("Password-protected PDFs are not supported.")
            if pdf.page_count > MAX_PDF_PAGES:
                raise ExtractionError(f"PDFs are limited to {MAX_PDF_PAGES} pages.")
            total = pdf.page_count
            ocr_available = settings.ocr_enabled
            for number, page in enumerate(pdf, start=1):
                text = page.get_text("text")
                if not text.strip() and ocr_available:
                    if ocr_pages >= settings.ocr_max_pages:
                        raise ExtractionError(
                            f"Scanned PDFs are limited to {settings.ocr_max_pages} pages for OCR."
                        )
                    try:
                        text = _ocr_page(page)
                        ocr_pages += 1
                    except OcrUnavailable:
                        ocr_available = False
                        text = ""
                if text.strip():
                    pages.append((number, text))
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("Could not read this PDF.") from exc
    if ocr_pages:
        logger.info("OCR used on %s page(s) of %s", ocr_pages, path.name)
    return Extracted(pages, total, ocr_pages)


def _extract_docx(path: Path) -> Extracted:
    try:
        document = DocxDocument(str(path))
        parts = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
    except Exception as exc:
        raise ExtractionError("Could not read this Word document.") from exc
    return Extracted([(None, "\n\n".join(parts))], None)


def _extract_text(path: Path) -> Extracted:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError) as exc:
        raise ExtractionError("Could not read this text file.") from exc
    return Extracted([(None, text)], None)


def _extract_audio(path: Path) -> Extracted:
    try:
        transcript = transcribe(path, settings.max_audio_minutes * 60)
    except TranscriptionError as exc:
        raise ExtractionError(str(exc)) from exc
    pages = group_segments(transcript.segments)
    if not pages:
        raise ExtractionError("No speech was found in this recording.")
    logger.info("Transcribed %s (%s, %.0f s)", path.name, transcript.language, transcript.duration)
    return Extracted(pages, None)


def extract(path: Path, kind: str) -> Extracted:
    if kind == "pdf":
        return _extract_pdf(path)
    if kind == "docx":
        return _extract_docx(path)
    if kind == "audio":
        return _extract_audio(path)
    return _extract_text(path)
