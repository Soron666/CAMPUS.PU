"""Exercise the DOCX and CSV loaders on real files.

Builds a Word document and a CSV with python-docx / the stdlib, then reads
them back through CAMPUS.PU's own loaders so the output can be read and
checked rather than assumed.

Run:
    python diagnostics/check_office_loaders.py
"""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.corpus.chunker import chunk_document
from campus_pu.corpus.loaders import load_document
from campus_pu.corpus.models import Document


def build_docx(path: Path) -> None:
    import docx

    document = docx.Document()
    document.add_heading("CSE 322 Software Engineering", level=1)
    document.add_paragraph(
        "This course covers the software development life cycle, requirements "
        "engineering, design patterns and testing."
    )
    document.add_heading("Course Outline", level=2)
    document.add_paragraph("Week 1: Introduction to SDLC.")
    document.add_paragraph("Week 2: Requirements gathering and elicitation.")

    table = document.add_table(rows=3, cols=3)
    rows = [
        ("Week", "Topic", "Marks"),
        ("1", "Introduction to SDLC", "10"),
        ("2", "Requirements gathering", "15"),
    ]
    for row, values in zip(table.rows, rows):
        for cell, value in zip(row.cells, values):
            cell.text = value

    document.save(str(path))


def build_csv(path: Path) -> None:
    rows = [
        ("Course Code", "Course Name", "Credits"),
        ("CSE-322", "Software Engineering", "3"),
        ("CSE-341", "Database Systems", "3"),
        ("CSE-441", "Artificial Intelligence", "4"),
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(rows)


def show(path: Path) -> None:
    loaded = load_document(path)
    print("=" * 74)
    print(f"{path.name}  title={loaded.title!r}  type={loaded.source_type}  blocks={len(loaded.pages)}")
    for index, page in enumerate(loaded.pages):
        print(f"  [{index}] sec={str(page.section)[:30]!r:34} {page.text[:90]}")
    document = Document(doc_id="probe", title=loaded.title, path=str(path), source_type=loaded.source_type)
    chunks = chunk_document(document, loaded)
    print(f"  -> {len(chunks)} chunks")
    for chunk in chunks:
        print(f"     #{chunk.ordinal} sec={str(chunk.section)[:28]!r:32} {chunk.text[:80]}")


def main() -> int:
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        docx_path = work / "cse322-outline.docx"
        csv_path = work / "course-list.csv"
        build_docx(docx_path)
        build_csv(csv_path)
        show(docx_path)
        show(csv_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
