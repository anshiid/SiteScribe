"""Builds the Arabic Word sample from evals/arabic_src (UTF-8 data, ASCII code).

Run from the backend folder:  python -m evals.make_sample_data_ar
The Arabic .txt and .md samples are plain files already in evals/samples_ar.
"""
import json
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "samples_ar"
SOURCE = HERE / "arabic_src" / "procurement_update.json"


def make_rtl(paragraph) -> None:
    paragraph._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
    for run in paragraph.runs:
        run._r.get_or_add_rPr().append(OxmlElement("w:rtl"))


def write_docx(path: Path, blocks: list) -> None:
    document = Document()
    for kind, text in blocks:
        if kind == "title":
            paragraph = document.add_heading(text, level=1)
        elif kind == "heading":
            paragraph = document.add_heading(text, level=2)
        else:
            paragraph = document.add_paragraph(text)
        make_rtl(paragraph)
    document.save(str(path))


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    blocks = json.loads(SOURCE.read_text(encoding="utf-8-sig"))
    write_docx(SAMPLES / "procurement_update_2026-11-16_ar.docx", blocks)
    for path in sorted(SAMPLES.iterdir()):
        print(f"created {path.name} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
