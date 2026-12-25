"""What leaves Mateen must not pass for an official record, and must not show who a student is."""

import json

import pytest
from docx import Document
from openpyxl import load_workbook

from mateen.cli import build
from mateen.report import BANNER


def outputs(files, tmp_path):
    notes = []
    build(files.course, files.grades, tmp_path / "out", None, notes.append)
    return tmp_path / "out", notes


def test_draft_is_on_every_page_and_in_every_file(files, tmp_path):
    out, _ = outputs(files, tmp_path)
    report = Document(next(out.glob("*.docx")))
    assert all(BANNER in s.header.paragraphs[0].text and not s.header.is_linked_to_previous for s in report.sections)
    book = load_workbook(out / "matrix.xlsx")
    assert BANNER in str(book.worksheets[0]["A3"].value) and all(BANNER in ws.oddHeader.center.text for ws in book)
    assert json.loads((out / "audit.json").read_text(encoding="utf-8"))["notice"] == BANNER


@pytest.mark.parametrize("key", ["443812345", "٤٤٣٨١٢٣٤٥", "44381234", "s4438123", "نورة سالم", "Sara Ali", "sara@example.com"])
def test_a_key_that_shows_who_the_student_is_stays_in_the_grade_file(files, tmp_path, key):
    files.write_grades([["S1", None, 20, 20, 30, 30], [key, None, 16, 10, 24, 15]])
    out, notes = outputs(files, tmp_path)
    book = load_workbook(out / "matrix.xlsx")
    cells = {str(c.value) for ws in book for row in ws.iter_rows() for c in row}
    assert key not in cells and {"S1", "row 3"} <= cells
    assert any("A3" in n and "row 3" in n for n in notes) and not any(key in n for n in notes)


@pytest.mark.parametrize("key", ["S1", "KXQ4RTM", "AB-CD-2", "student 7", "X1234"])
def test_a_code_stays_as_it_is(files, tmp_path, key):
    files.write_grades([[key, None, 20, 20, 30, 30]])
    out, notes = outputs(files, tmp_path)
    assert not any("student_key" in n for n in notes)


def test_few_students_are_pointed_out(files, tmp_path):
    """With two students, a share of 50% says how each one did."""
    files.write_grades([["S1", None, 20, 20, 30, 30], ["S2", None, 16, 10, 24, 15]])
    assert any(n.startswith("Only 2 students") for n in outputs(files, tmp_path)[1])
