"""What is wrong in a grade file is told cell by cell, and corrected from the window."""

import pytest
from conftest import GOLDEN_ROWS, HEADER
from openpyxl import load_workbook

from mateen.inputs import load_course, load_grades
from mateen.repair import mend, wrong


@pytest.fixture
def case(files):
    def _case(changes, sheet="Grades"):
        rows = [list(r) for r in GOLDEN_ROWS]
        for (row, col), value in changes.items():
            rows[row][col] = value
        files.write_grades(rows, HEADER, sheet)
        return files.grades, load_course(files.course)

    return _case


def test_each_cell_says_who_where_and_what(case):
    path, course = case({(0, 2): 85, (1, 3): None, (2, 4): "غايب", (3, 5): "7,5", (4, 1): "نايم"})
    seen = wrong(path, course)
    assert not seen["rest"]
    assert [(c["place"], c["student"], c["item"], c["value"], c["kind"], c["most"], c["guess"]) for c in seen["cells"]] == [
        ("C2", "S1", "m1", "85", "range", "20", ""),
        ("D3", "S2", "m2", "", "empty", "20", ""),
        ("E4", "S3", "f1", "غايب", "number", "30", "absent"),
        ("F5", "S4", "f2", "7,5", "number", "30", "7.5"),
        ("B6", "S5", "status", "نايم", "status", "", ""),
    ]


def test_a_clean_file_has_nothing_wrong(files):
    assert wrong(files.grades, load_course(files.course)) == {"file": "grades.xlsx", "cells": [], "rest": [], "fresh": False}


def test_a_name_or_a_university_number_is_not_repeated(case):
    path, course = case({(0, 0): "441234567", (0, 2): 85})
    assert wrong(path, course)["cells"][0]["student"] == "" and wrong(path, course)["cells"][0]["row"] == 2


def test_corrections_are_written_and_the_rest_is_left_alone(case):
    path, course = case({(0, 2): 85, (1, 3): None, (2, 4): "غايب", (4, 1): "نايم"})
    assert mend(path, course, {"Grades!C2": "8.5", "Grades!D3": "٧", "Grades!E4": "غائب", "Grades!B6": "منسحب"}) == {"done": 4, "bad": []}
    ws = load_workbook(path)["Grades"]
    assert (ws["C2"].value, ws["D3"].value, ws["E4"].value, ws["B6"].value) == (8.5, 7, "absent", "withdrawn")
    assert ws["C3"].value == 16
    load_grades(path, course)


def test_the_arabic_file_keeps_its_arabic_words(case):
    path, course = case({(2, 4): "ما حضر", (4, 1): "نايم"}, sheet="درجات متين")
    assert wrong(path, course)["cells"][0]["guess"] == "غائب"
    mend(path, course, {"درجات متين!E4": "غائب", "درجات متين!B6": "نشط"})
    ws = load_workbook(path)["درجات متين"]
    assert (ws["E4"].value, ws["B6"].value) == ("غائب", "نشط")


@pytest.mark.parametrize("text", ["21", "-1", "كثير", "", "=1+1", "لم يختر"])
def test_a_correction_that_is_wrong_too_is_refused(case, text):
    path, course = case({(0, 2): 85})
    before = path.read_bytes()
    assert mend(path, course, {"Grades!C2": text}) == {"done": 0, "bad": ["Grades!C2"]}
    assert path.read_bytes() == before


def test_only_a_wrong_cell_can_be_written(case):
    path, course = case({(0, 2): 85})
    assert mend(path, course, {"Grades!C3": "5", "Sheet9!A1": "5"})["bad"] == ["Grades!C3", "Sheet9!A1"]


def test_a_file_open_in_excel_is_not_written(case):
    path, course = case({(0, 2): 85})
    (path.parent / f"~${path.name}").touch()
    with pytest.raises(PermissionError):
        mend(path, course, {"Grades!C2": "8"})


def test_a_heading_that_is_missing_stands_apart(files):
    files.write_grades([r[:5] for r in GOLDEN_ROWS], HEADER[:5])
    seen = wrong(files.grades, load_course(files.course))
    assert not seen["cells"] and "f2" in seen["rest"][0]


def test_a_file_that_nobody_filled_in_yet_is_told_apart(case):
    empty = {(row, col): None for row in range(len(GOLDEN_ROWS)) for col in range(2, len(HEADER))}
    assert wrong(*case(empty))["fresh"] is True
    first = next((r, c) for (r, c) in empty)
    assert wrong(*case({k: v for k, v in empty.items() if k != first}))["fresh"] is False


def test_a_total_that_does_not_agree_is_offered_as_the_marks_add_up(files):
    course = load_course(files.course)
    first = course.assessments[0]
    items = [i.id for i in course.items if i.assessment == first.id]
    header, rows = [*HEADER, f"{first.id} total"], [list(r) for r in GOLDEN_ROWS]
    added = sum(rows[0][HEADER.index(i)] for i in items)
    files.write_grades([[*r, added - 1 if n == 0 else None] for n, r in enumerate(rows)], header, "Grades")
    cell, = wrong(files.grades, course)["cells"]
    assert (cell["kind"], cell["value"], cell["guess"]) == ("total", str(added - 1), str(added))
