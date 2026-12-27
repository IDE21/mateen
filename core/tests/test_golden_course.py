"""The golden course: Mateen must give the answers in answers.json, which were made without Mateen."""

import json
import shutil
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook

from mateen.cli import main

GOLDEN = Path(__file__).parents[2] / "examples" / "golden-course"
ANSWERS = json.loads((GOLDEN / "answers.json").read_text(encoding="utf-8"))
SHOWN = ANSWERS["shown"]


@pytest.fixture
def out(tmp_path):
    assert main(["build", str(GOLDEN / "course.toml"), str(GOLDEN / "grades.xlsx"), "--out", str(tmp_path / "out")]) == 0
    return tmp_path / "out"


def matrix_answers(wb) -> tuple[dict, dict]:
    """(each student's outcomes, the summary) as the Achievement sheet shows them."""
    rows = list(wb["Achievement"].iter_rows(values_only=True))
    columns = {code: n for n, (code, part) in enumerate(zip(rows[1], rows[2])) if part == "Achieved"}
    label = {r[0]: r for r in rows if r[0]}
    students = {
        key: {c: None if label[key][n] in (None, "") else bool(label[key][n]) for c, n in columns.items()}
        for key in ANSWERS["students"]
    }
    names = ("Students achieved", "Students counted", "Actual level", "Target met")
    return students, {c: [label[name][n] for name in names] for c, n in columns.items()}


def test_matrix(out, recalc):
    wb = recalc(out / "matrix.xlsx")
    students, summary = matrix_answers(wb)
    assert students == ANSWERS["students"]
    for code, want in ANSWERS["achieved"].items():
        achieved, counted, actual, met = summary[code]
        assert (achieved, counted, met) == (want["achieved"], want["counted"], SHOWN["clos"][code][2])
        assert actual == pytest.approx(want["achieved"] / want["counted"])
    items = {r[0]: r for r in wb["Mapping"].iter_rows(min_row=5, values_only=True) if r[0]}
    assert {i: r[4] for i, r in items.items()} == pytest.approx(ANSWERS["item_weight"])
    assert {i: r[5] for i, r in items.items()} == ANSWERS["item_clo"]


def test_report(out):
    tables = [[[c.text for c in r.cells] for r in t.rows] for t in Document(next(out.glob("*.docx"))).tables]
    facts = dict(tables[0])
    assert tuple(v for k, v in facts.items() if k.startswith("Number of Students")) == (SHOWN["started"], SHOWN["completed"])
    heads, numbers, percents = tables[1]
    grades = {g: (n, p) for g, n, p in zip(heads[1:], numbers[1:], percents[1:], strict=True)}
    assert grades == {g: tuple(v) for g, v in SHOWN["grades"].items()}
    clos = {r[0]: (r[4], r[5].partition("\n")[0]) for r in tables[2] if r[0] in SHOWN["clos"]}
    assert clos == {c: tuple(v[:2]) for c, v in SHOWN["clos"].items()}


def test_audit(out):
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    assert {c["code"]: {k: c[k] for k in ("achieved", "counted")} for c in audit["clos"]} == ANSWERS["achieved"]
    assert {c["code"]: "Yes" if c["met_target"] else "No" for c in audit["clos"]} == {c: v[2] for c, v in SHOWN["clos"].items()}


def test_one_wrong_mark_is_noticed(tmp_path, recalc):
    """The student at exactly 80% of outcome 2.1 loses half a mark: the comparison must fail."""
    key = next(k for k, why in ANSWERS["traps"].items() if why.startswith("24 of 30"))
    grades = tmp_path / "grades.xlsx"
    shutil.copy(GOLDEN / "grades.xlsx", grades)
    wb = load_workbook(grades)
    ws = wb["Grades"]
    row = next(r for r in ws.iter_rows(min_row=2) if r[0].value == key)
    for name in ("final_q3", "final total"):
        cell = row[next(c.column for c in ws[1] if c.value == name) - 1]
        cell.value -= 0.5
    wb.save(grades)
    assert main(["build", str(GOLDEN / "course.toml"), str(grades), "--out", str(tmp_path / "out")]) == 0
    students, summary = matrix_answers(recalc(tmp_path / "out" / "matrix.xlsx"))
    wrong = [(k, c) for k, s in students.items() for c, v in s.items() if v != ANSWERS["students"][k][c]]
    assert wrong == [(key, "2.1")]
    assert summary["2.1"][0] == ANSWERS["achieved"]["2.1"]["achieved"] - 1


def outline(path) -> list[str]:
    """Lettered section titles, as in TP-154: "A. Student Results"."""
    return [p.text.lower() for p in Document(path).paragraphs if p.style.name == "Heading 1"]


def test_report_has_every_section_and_fact_of_the_expected_one(out):
    ours, expected = next(out.glob("*.docx")), GOLDEN / "expected-report.docx"
    assert outline(ours) == outline(expected)
    ours, expected = Document(ours), Document(expected)
    facts, want = ({r.cells[0].text: r.cells[1].text for r in d.tables[0].rows} for d in (ours, expected))
    assert facts.pop("Section") == "01"  # Mateen's own line, for the file name
    assert facts == want
    for title in ("Grade", "Action"):
        assert values(find(ours, title)) == values(find(expected, title))


def values(table) -> list[list[str]]:
    """The heading row, then each row without its label."""
    first, *rows = [[c.text for c in r.cells] for r in table.rows]
    return [first, *(r[1:] for r in rows)]


def find(doc, title):
    return next(t for t in doc.tables if t.cell(0, 0).text == title)
