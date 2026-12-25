"""Tests 7 and 16. The specification or a paper is wrong, and the instructor approves everything without reading.

The list of errors was written first. Pass: each one is shown, is still shown after confirming, and the same course without the error shows nothing.
"""

from pathlib import Path

import pytest
from docx import Document

from mateen.check import write_check
from mateen.cli import read_files
from mateen.inputs import load_course
from mateen.model import InputError
from mateen.review import change, confirm, view

CLOS = [("1.1", "Define the parts of a network", "K1", "Midterm exam, Final exam"), ("2.1", "Design an address plan", "S2", "Final exam"), ("3.1", "Work in a team", "V1", "Project")]
WEIGHTS = [("Midterm exam", "30%"), ("Project", "20%"), ("Final exam", "50%")]
PAPERS = {
    "midterm.docx": ["Question 1 (10 marks): Define a router and a switch. CLO 1.1", "Question 2 (20 marks): List the layers and what each does. CLO 1.1", "Total: 30 marks"],
    "final.docx": ["Question 1 (20 marks): Define latency and bandwidth. CLO 1.1", "Question 2 (30 marks): Design the addresses of three offices. CLO 2.1", "Total: 50 marks"],
    "project.docx": ["Question 1 (20 marks): Share the work and report it together. CLO 3.1"],
}  # fmt: skip


def table(doc, rows):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    for row in rows:
        for cell, value in zip(t.add_row().cells, row, strict=True):
            cell.text = value
    doc.add_paragraph()


def course(folder: Path, clos=None, weights=None, papers=None) -> Path:
    doc = Document()
    table(doc, [("Course Title:", "Networks"), ("Course Code:", "NET1"), ("Program:", "IT"), ("Department:", "IT"), ("College:", "Computing"), ("Institution:", "Example University")])
    table(doc, [("Code", "Course Learning Outcomes", "PLO", "Assessment Methods"), *(clos or CLOS)])
    table(doc, [("Assessment Activities", "Percentage"), *(weights or WEIGHTS)])
    doc.save(folder / "specification.docx")
    files = []
    for name, lines in ({**PAPERS, **(papers or {})}).items():
        if lines:
            doc = Document()
            for line in lines:
                doc.add_paragraph(line)
            doc.save(folder / name)
            files.append(folder / name)
    spec, questions = read_files(folder / "specification.docx", files)
    write_check(folder / "course.xlsx", spec, questions, "test")
    return folder / "course.xlsx"


def approve_blindly(book: Path) -> list[str]:
    """Fill what is asked for, say yes to everything, and return all that Mateen still shows."""
    for f, value in {"academic_year": "2026", "semester": "First", "instructor": "A", "coordinator": "A", "section": "1", "mastery_threshold": "80%", "source": "Policy", "checked": "yes"}.items():
        change(book, "course", 0, f, value)
    confirm(book, [q["row"] for q in view(book)["questions"]])
    seen = view(book)
    shown = [q["note"] for q in seen["questions"] if q["note"]] + [f"odd: {q['assessment']} and {q['outcome']}" for q in seen["questions"] if q["odd"]] + [c["unclear"] for c in seen["clos"] if c["unclear"]]
    try:
        load_course(book)
    except InputError as e:
        shown += e.problems
    return shown


def test_a_sound_course_shows_nothing(tmp_path):
    assert approve_blindly(course(tmp_path)) == []


def swap(rows, n, column, value):
    return [tuple(value if i == n and c == column else x for c, x in enumerate(r)) for i, r in enumerate(rows)]


ERRORS = {
    "the weights add up to 95": (dict(weights=swap(WEIGHTS, 1, 1, "15%")), "95"),
    "a weight is missing": (dict(weights=swap(WEIGHTS, 1, 1, "")), "weight"),
    "two outcomes with one code": (dict(clos=swap(CLOS, 1, 0, "1.1")), "1.1"),
    "an outcome no question measures": (dict(clos=[*CLOS, ("2.2", "Test a firewall", "S3", "Final exam")]), "2.2"),
    "an outcome measured elsewhere than the specification says": (dict(clos=swap(CLOS, 1, 3, "Project")), "Final exam and 2.1"),
    "the specification measures by something that is not assessed": (dict(clos=swap(CLOS, 1, 3, "Final exam, Lab report")), "Lab report"),
    "the paper names an outcome that is not there": (dict(papers={"final.docx": [PAPERS["final.docx"][0], PAPERS["final.docx"][1].replace("2.1", "2.7")]}), "2.7"),
    "the paper's total is not the sum": (dict(papers={"midterm.docx": [*PAPERS["midterm.docx"][:2], "Total: 25 marks"]}), "25"),
    "the same question in two papers": (dict(papers={"final.docx": [*PAPERS["final.docx"][:2], "Question 3 (5 marks): Define a router and a switch. CLO 1.1"]}), "same text"),
    "a question number is skipped": (dict(papers={"midterm.docx": [PAPERS["midterm.docx"][0], PAPERS["midterm.docx"][1].replace("Question 2", "Question 3")]}), "Question 2"),
    "a question without marks": (dict(papers={"midterm.docx": [PAPERS["midterm.docx"][0], "Question 2: List the layers. CLO 1.1"]}), "marks"),
    "no paper for an assessment": (dict(papers={"midterm.docx": None}), "whole assessment"),
    "a question on two outcomes": (dict(papers={"final.docx": [PAPERS["final.docx"][0], PAPERS["final.docx"][1] + ", 1.1"]}), "more than one outcome"),
    "a paper of no known assessment": (dict(papers={"midterm.docx": None, "sheet.docx": PAPERS["midterm.docx"]}), "assessment"),
    "marks of the parts differ from the question": (dict(papers={"midterm.docx": [PAPERS["midterm.docx"][0], "Question 2 (20 marks): Layers. CLO 1.1", "a) List them. (8 marks)", "b) Say what each does. (10 marks)"]}), "18|8, 10|20, 8"),
    "an outcome without a program outcome": (dict(clos=swap(CLOS, 1, 2, "")), "plo"),
}  # fmt: skip


@pytest.mark.parametrize("name", ERRORS)
def test_an_error_is_shown_even_after_approving_blindly(tmp_path, name):
    how, words = ERRORS[name]
    shown = approve_blindly(course(tmp_path, **how))
    assert any(w.lower() in s.lower() for w in words.split("|") for s in shown), shown
