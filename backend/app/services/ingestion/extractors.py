from dataclasses import dataclass
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

MAX_PDF_PAGES = 500


class ExtractionError(Exception):
    """A problem with the document that we can explain to the user."""


@dataclass
class Extracted:
    pages: list[tuple[int | None, str]]
    page_count: int | None


def _extract_pdf(path: Path) -> Extracted:
    pages: list[tuple[int | None, str]] = []
    try:
        with pymupdf.open(path) as pdf:
            if pdf.needs_pass:
                raise ExtractionError("Password-protected PDFs are not supported.")
            if pdf.page_count > MAX_PDF_PAGES:
                raise ExtractionError(f"PDFs are limited to {MAX_PDF_PAGES} pages.")
            total = pdf.page_count
            for number, page in enumerate(pdf, start=1):
                text = page.get_text("text")
                if text.strip():
                    pages.append((number, text))
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("Could not read this PDF.") from exc
    return Extracted(pages, total)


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


def extract(path: Path, kind: str) -> Extracted:
    if kind == "pdf":
        return _extract_pdf(path)
    if kind == "docx":
        return _extract_docx(path)
    return _extract_text(path)
