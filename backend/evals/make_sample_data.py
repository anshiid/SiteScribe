"""Generates the fake Marina Heights Tower documents used by the evaluation.

Run from the backend folder:  python -m evals.make_sample_data
"""
from pathlib import Path

import pymupdf
from docx import Document

SAMPLES = Path(__file__).resolve().parent / "samples"

KICKOFF = """MARINA HEIGHTS TOWER - PROJECT KICKOFF MEETING
Date: 2 November 2026
Attendees: Ahmed Khan (Project Manager), Sara Ali (Site Engineer), Lina Haddad (Procurement), Omar Said (Safety Officer)

1. Project overview
The team agreed that the tower will have 32 floors. The approved budget for phase one is 4.2 million dirhams. The next meeting will take place on 9 November 2026.

2. Permits
The permit office is currently slow and approval may take up to six weeks. Ahmed will submit the building permit application by 13 November 2026.

3. Site preparation
Sara will complete the site survey by 9 November 2026. Excavation can only start after the site survey is complete. Sara will start excavation on 23 November 2026.

4. Procurement and safety
Lina will confirm the steel supplier by 16 November 2026. Omar will prepare the site safety plan by 20 November 2026.

Meeting closed at 11:30.
"""

PROCUREMENT = [
    ("title", "Procurement Update Meeting"),
    ("text", "Date: 16 November 2026"),
    ("text", "Attendees: Lina Haddad, Ahmed Khan, Sara Ali, Omar Said"),
    ("heading", "Supplier"),
    (
        "text",
        "Lina confirmed Gulf Steel Trading as the steel supplier. The steel order value is "
        "1.8 million dirhams.",
    ),
    ("heading", "Orders and delivery"),
    (
        "text",
        "Lina will place the steel order by 20 November 2026. Lina will receive the steel "
        "delivery on site by 7 December 2026. Steel delivery may be delayed by two weeks "
        "because of port congestion at Jebel Ali.",
    ),
    ("heading", "Construction sequence"),
    (
        "text",
        "Steel frame erection cannot begin until the steel delivery is complete. Sara will "
        "begin steel frame erection on 14 December 2026.",
    ),
    ("heading", "Safety"),
    ("text", "Omar will schedule safety induction training for all workers by 27 November 2026."),
]

SAFETY_PAGES = [
    """SITE SAFETY INSPECTION REPORT
Project: Marina Heights Tower
Inspection date: 23 November 2026

Findings
The scaffolding on the east side lacks proper edge protection. This is a critical safety hazard and work in that area must stop until it is fixed. Three workers were found without helmets near the gate.

Required actions
Omar will install edge protection on the east scaffolding by 25 November 2026.
""",
    """Follow-up
Sara will submit the corrected scaffold certificate to the inspector by 4 December 2026.

Inspector
This inspection was carried out by Eng. Khalid Mansour of the municipality safety department.
""",
]

PROGRESS = """# Weekly Progress Note - 30 November 2026

## Progress
The site survey was completed on 8 November 2026. Excavation started on 24 November 2026, one day late. Excavation is 60 percent complete.

## Issues
The building permit has still not been approved, which blocks piling work. Piling work cannot start until the building permit is approved.

## Next steps
- Ahmed will obtain the building permit approval by 10 December 2026.
- Ahmed will update the client on the permit status by 4 December 2026.
- Sara will finish excavation of the foundation level by 11 December 2026.
- Sara will start piling work on 14 December 2026.
"""


def write_docx(path: Path, blocks: list[tuple[str, str]]) -> None:
    document = Document()
    for kind, text in blocks:
        if kind == "title":
            document.add_heading(text, level=1)
        elif kind == "heading":
            document.add_heading(text, level=2)
        else:
            document.add_paragraph(text)
    document.save(str(path))


def write_pdf(path: Path, pages: list[str]) -> None:
    pdf = pymupdf.open()
    for text in pages:
        page = pdf.new_page()
        leftover = page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=11, fontname="helv")
        if leftover < 0:
            raise ValueError("The text does not fit on the page")
    pdf.save(str(path))
    pdf.close()


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    (SAMPLES / "kickoff_meeting_2026-11-02.txt").write_text(KICKOFF, encoding="utf-8", newline="\n")
    write_docx(SAMPLES / "procurement_update_2026-11-16.docx", PROCUREMENT)
    write_pdf(SAMPLES / "safety_inspection_report_2026-11-23.pdf", SAFETY_PAGES)
    (SAMPLES / "weekly_progress_2026-11-30.md").write_text(PROGRESS, encoding="utf-8", newline="\n")
    for path in sorted(SAMPLES.iterdir()):
        print(f"created {path.name} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
