"""Excel, Word and PDF for everything that Mateen reads, and each file known by what is in it."""

import pytest
from conftest import GOLDEN_ROWS
from docx import Document
from forms import make_form
from openpyxl import Workbook
from test_app import GOLDEN

from mateen.app import App
from mateen.inputs import load_course, load_grades
from mateen.intake import _open, _rows, read_questions, read_specification
from mateen.model import InputError
from mateen.roster import load_roster, student_numbers
from mateen.sorting import kind_of

NAMES = ["Midterm exam", "Final exam"]


def book(path, **sheets):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name.replace("_", " "))
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


def word(path, *tables, before=""):
    doc = Document()
    if before:
        doc.add_paragraph(before)
    for rows in tables:
        t = doc.add_table(len(rows), len(rows[0]))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                t.cell(r, c).text = "" if value is None else str(value)
        doc.add_paragraph()
    doc.save(path)
    return path


SPEC = [
    ["Course Title", "Data Structures"], ["Course Code", "DS2221"], [],
    ["Code", "Course Learning Outcomes", "PLO Code", "Assessment Methods"], [1, "Knowledge and Understanding"],
    [1.1, "Explain core structures", "K3", "Midterm exam"], ["2", "Skills"], ["2.1", "Write programs", "S1", "Final exam"], [],
    ["#", "Assessment Activities", "Percentage"], [1, "Midterm exam", 0.4], [2, "Final exam", 0.6],
]  # fmt: skip


# --- A specification and questions in Excel


@pytest.mark.parametrize("gap", [True, False])
def test_a_specification_in_excel(tmp_path, gap):
    path = book(tmp_path / "spec.xlsx", Sheet1=[r for r in SPEC if r or gap])
    found = read_specification(path)
    assert found.course["title"].value == "Data Structures" and found.course["code"].value == "DS2221"
    assert [(c.code, c.domain, c.text, c.plo) for c in found.clos] == [
        ("1.1", "knowledge", "Explain core structures", "K3"), ("2.1", "skills", "Write programs", "S1")]  # fmt: skip
    assert [a.name for a in found.assessments] == NAMES
    assert found.clos[0].source == f"spec.xlsx, sheet Sheet1, row {6 if gap else 5}"


def test_a_share_is_read_as_excel_shows_it(tmp_path):
    from openpyxl import load_workbook

    path = book(tmp_path / "spec.xlsx", S=SPEC)
    wb = load_workbook(path)
    for row in (11, 12):
        wb["S"][f"C{row}"].number_format = "0%"
    wb["S"]["A6"], wb["S"]["A6"].number_format = 1.1, "0.00"
    wb.save(path)
    found = read_specification(path)
    assert [a.weight for a in found.assessments] == [40, 60] and found.clos[0].code == "1.10"


def test_the_same_specification_in_word_and_in_excel(tmp_path):
    """Its tables copied to Excel give the same outcomes and assessments."""
    source = GOLDEN / "specification.docx"
    rows = []
    for t in _open(source).tables:
        rows += [*_rows(t._tbl), []]
    there, here = read_specification(source), read_specification(book(tmp_path / "s.xlsx", Spec=rows))
    assert [(c.code, c.domain, c.text, c.plo, c.methods) for c in here.clos] == [(c.code, c.domain, c.text, c.plo, c.methods) for c in there.clos] != []
    assert [(a.name, a.weight) for a in here.assessments] == [(a.name, a.weight) for a in there.assessments] != []


def test_questions_in_excel_with_a_sheet_for_each_exam(tmp_path):
    head = ["No", "Question", "Marks", "CLO"]
    path = book(tmp_path / "all.xlsx", Midterm=[head, [1, "Define a stack", 5, "1.1"], [2, "Define a queue", 2.5, "1.1"]], Final_exam=[head, [1, "Write a tree", 10, 2.1]])
    found = read_questions(path, NAMES, ["1.1", "2.1"])
    assert [(q.label, q.assessment, q.marks, q.text, q.outcome) for q in found] == [
        ("Q1", "Midterm exam", 5, "Define a stack", "1.1"), ("Q2", "Midterm exam", 2.5, "Define a queue", "1.1"), ("Q1", "Final exam", 10, "Write a tree", "2.1")]  # fmt: skip
    assert found[2].source == "all.xlsx, sheet Final exam, row 2"


@pytest.mark.parametrize("make", [lambda p, rows: book(p.with_suffix(".xlsx"), Sheet1=rows), lambda p, rows: word(p.with_suffix(".docx"), rows)])
def test_a_column_that_names_the_exam(tmp_path, make):
    rows = [["الاختبار", "السؤال", "الدرجة"], ["Midterm", "Define a stack", 5], ["Final", "Write a tree", 10], ["Oral", "Say why", 3]]
    found = read_questions(make(tmp_path / "bank", rows), NAMES, [])
    assert [(q.assessment, q.marks) for q in found] == [("Midterm exam", 5), ("Final exam", 10), ("", 3)]


def test_questions_typed_line_by_line_in_excel(tmp_path):
    path = book(tmp_path / "Midterm.xlsx", ورقة1=[["Q1. Define a stack (5 marks)"], ["Give an example."], ["Q2. Define a queue (3 marks)"]])
    found = read_questions(path, NAMES, [])
    assert [(q.label, q.assessment, q.marks) for q in found] == [("Q1", "Midterm exam", 5), ("Q2", "Midterm exam", 3)]
    assert "Give an example." in found[0].text


def test_a_hidden_sheet_is_not_read(tmp_path):
    from openpyxl import load_workbook

    path = book(tmp_path / "Midterm.xlsx", Paper=[["Q1. Define a stack (5 marks)"]], Notes=[["Q2. Ignore this (3 marks)"]])
    wb = load_workbook(path)
    wb["Notes"].sheet_state = "hidden"
    wb.save(path)
    assert len(read_questions(path, NAMES, [])) == 1


# --- A class list and marks in Word, PDF and Excel

LIST = [["الرقم الجامعي", "اسم الطالب"], [990001, "Test Student 01"], [990002, "Test Student 02"], [990003, "Test Student 03"]]


def test_a_class_list_in_word(tmp_path, files):
    path = word(tmp_path / "class.docx", LIST[:3], [LIST[0], LIST[3]], before="Section 1")  # the headings again on the next page
    assert student_numbers(path) == {"990001", "990002", "990003"}
    students, _ = load_roster(path, load_course(files.course))
    assert [(s.number, s.name) for s in students] == [(str(n), name) for n, name in LIST[1:]]


def marks(course, head=lambda i, a: f"{a} {i.id.rsplit('_', 1)[-1]}", count=3):
    names = {a.id: a.name for a in course.assessments}
    return [["Student ID", "Status", *(head(i, names[i.assessment]) for i in course.items)], *([990001 + n, "", *(float(i.max) for i in course.items)] for n in range(count))]


def test_marks_under_the_instructors_own_headings(tmp_path, files):
    """By the name of the item, in any case. The marks go to the grade file with a new code for each student."""
    course = load_course(files.course)
    rows = marks(course, lambda i, a: i.id.upper().replace("_", " "))
    rows[2][1], rows[3][3] = "منسحب", "غائب"
    students, notes = load_roster(book(tmp_path / "m.xlsx", Marks=rows), course)
    first = course.items[0]
    assert students[0].marks[first.id] == first.max and students[1].status == "withdrawn" and students[2].marks[course.items[1].id] == "absent"
    assert f"Marks were found for {len(course.items)} of {len(course.items)} questions." in notes


@pytest.mark.parametrize("head", ["Midterm Q{}", "اختبار نصفي س{}", "Midterm exam - Question {}", "نصفي السؤال {}"])
def test_marks_headed_by_the_exam_and_the_number(tmp_path, head):
    from fractions import Fraction

    from mateen.roster import item_of
    from mateen.model import Assessment, Item

    arabic = "ن" in head
    exams = [Assessment("mid", "الاختبار النصفي" if arabic else "Midterm exam", Fraction(40)), Assessment("fin", "الاختبار النهائي" if arabic else "Final exam", Fraction(60))]
    items = [Item(f"{a}_q{n}", a, Fraction(5), "1.1") for a in ("mid", "fin") for n in (1, 2, 11)]
    assert [item_of(head.format(n), exams, items) for n in (1, 2, 11, 3)] == ["mid_q1", "mid_q2", "mid_q11", None]
    assert item_of("Q1", exams, items) is None  # of which exam?


def test_a_mark_above_the_most_is_a_problem_and_a_word_is_a_note(tmp_path, files):
    course = load_course(files.course)
    rows = marks(course, lambda i, a: i.id)
    rows[1][2] = 999
    with pytest.raises(InputError, match="C2: must be between 0 and"):
        load_roster(book(tmp_path / "m.xlsx", Marks=rows), course)
    rows[1][2] = "later"
    students, notes = load_roster(book(tmp_path / "n.xlsx", Marks=rows), course)
    assert course.items[0].id not in students[0].marks and "C2 was not copied: it is not a number." in notes


# --- Each file is known by what is in it


@pytest.fixture
def pile(tmp_path, files):
    course = load_course(files.course)
    files.write_grades(GOLDEN_ROWS)
    spec = [r for r in SPEC]
    empty = make_form(tmp_path / "form.docx", "ar")
    (tmp_path / "old.doc").write_bytes(b"x")
    (tmp_path / "list.xls").write_bytes(b"x")
    return {
        "grades": files.grades, "form": empty, "old": tmp_path / "old.doc",
        "specification": book(tmp_path / "spec.xlsx", S=spec), "paper": book(tmp_path / "Midterm.xlsx", S=[["No", "Question", "Marks"], [1, "Define a stack", 5]]),
        "students": word(tmp_path / "class.docx", LIST), "marks": book(tmp_path / "m.xlsx", S=marks(course, lambda i, a: i.id)),
        "other": book(tmp_path / "budget.xlsx", S=[["Item", "Cost"], ["Paper", 5]]),
    }  # fmt: skip


def test_what_each_file_is(pile):
    want = {"marks": "students"}
    assert {k: kind_of(p) for k, p in pile.items()} == {k: want.get(k, k) for k in pile}
    assert kind_of(pile["old"].with_name("list.xls")) == "old"
    assert kind_of(GOLDEN / "specification.docx") == "specification" and kind_of(GOLDEN / "questions.docx") == "paper"
    assert kind_of(GOLDEN / "pdf" / "specification.pdf") == "specification" and kind_of(GOLDEN / "pdf" / "questions.pdf") == "paper"
    assert kind_of(GOLDEN / "expected-report.docx") == "report"


def test_an_excel_file_that_does_not_open_is_not_called_empty(tmp_path):
    for n, path in enumerate((tmp_path / "junk.xlsx", tmp_path / "none.xlsx", tmp_path / "gone.xlsx")):
        if n < 2:
            path.write_bytes(b"PK junk" * (1 - n))
        app = App()
        app._take([path])
        assert app.status()["given"][0]["kind"] == "shut"
        assert app.status()["notes"] == [f"{path.name}: the file cannot be opened, so it was left out."]


def test_the_cover_of_an_exam_is_not_a_class_list(tmp_path):
    path = word(tmp_path / "Midterm.docx", [["Student Name", ""], ["Student ID", ""]], [["Student ID", "Name"], ["", ""]], before="Q1. Define a stack (5 marks)")
    assert kind_of(path) == "paper"


def test_all_of_them_at_once(pile, files, tmp_path):
    app = App(memory=tmp_path / "home" / "s.json")
    app._take([pile[k] for k in ("grades", "form", "old", "specification", "paper", "students", "other")])
    seen = app.status()
    assert seen["files"] == {"specification": "spec.xlsx", "papers": "Midterm.xlsx", "form": "form.docx"}
    assert seen["waiting"] == {"grades": files.grades.name, "students": "class.docx"}
    assert seen["notes"] == [
        "old.doc: this is the old format of Word or Excel. Open it, save it as .docx or .xlsx, and choose that.",
        "budget.xlsx: no outcomes, questions, students or marks were found in it, so it was left out.",
    ]
    app._files["course"] = files.course
    app.approve()
    assert app.status()["files"]["grades"] == files.grades.name and app.status()["files"]["students"] == "class.docx" and not app.status()["waiting"]


def test_what_waits_is_forgotten_with_the_next_course(pile):
    app = App()
    app._take([pile["students"]])
    assert app.restart()["waiting"] == {}


def test_the_instructors_own_marks_become_the_grade_file(pile, files):
    """Chosen as the grade sheet, or given with the rest: no copying by hand."""
    app = App()
    app._files["course"] = files.course
    app.approve()
    app._ask = lambda kind: str(pile["marks"])
    seen = app.pick("grades")
    assert seen["files"]["grades"] != pile["marks"].name and seen["ready"] and not seen["problems"]
    course = load_course(files.course)
    students, _ = load_grades(app._files["grades"], course)
    assert len(students) == 3 and all(s.scores == {i.id: i.max for i in course.items} for s in students)
    assert not any("99000" in s.key for s in students)


def test_a_list_without_marks_does_not_become_the_grade_file(pile, files):
    app = App()
    app._files["course"] = files.course
    app.approve()
    app._ask = lambda kind: str(pile["students"])
    seen = app.pick("grades")
    assert "grades" not in seen["files"] and seen["files"]["students"] == "class.docx" and seen["gradeswhy"] == "list"


def test_a_report_is_not_taken_for_an_exam():
    app = App()
    app._take([GOLDEN / "expected-report.docx"])
    assert app.status()["files"] == {} and app.status()["notes"] == [
        "expected-report.docx: this is a course report, not an exam. For last time's results, give it to Mateen in the check, under last time."]  # fmt: skip


def test_every_choice_offers_excel_word_and_pdf():
    from mateen.app import KINDS

    for kind in ("files", "specification", "papers", "students", "class", "grades"):
        assert all(x in KINDS[kind][0] for x in ("*.xlsx", "*.docx", "*.pdf")), kind


def test_words_and_numbers_that_a_narrow_column_broke(tmp_path, files):
    """A PDF gives each line of a cell, and a long number or heading goes on in the next one."""
    course = load_course(files.course)
    rows = marks(course, lambda i, a: i.id[:3] + " " + i.id[3:])
    rows[0][:2] = ["الرقم الجام عي", "الحال ة"]
    for n, row in enumerate(rows[1:]):
        row[:2] = [f"443800 00{n}", "منسح ب" if n == 1 else ""]
    path = word(tmp_path / "m.docx", rows)
    assert kind_of(path) == "students" and student_numbers(path) == {f"44380000{n}" for n in range(3)}
    students, _ = load_roster(path, course)
    assert students[0].number == "443800000" and students[0].marks == {i.id: i.max for i in course.items} and students[1].status == "withdrawn"


def test_totals_are_not_missed_when_every_mark_is_there(tmp_path, files):
    course = load_course(files.course)
    _, notes = load_roster(book(tmp_path / "m.xlsx", S=marks(course, lambda i, a: i.id)), course)
    assert not any(n.startswith("totals") for n in notes)


def test_a_report_of_another_kind():
    assert kind_of(GOLDEN.parent / "synthetic-courses" / "networks-en" / "correct-report.docx") == "report"


def test_a_list_over_two_pages_keeps_its_columns(tmp_path, files):
    """The second page has no headings, and may look as if it is read from the right. A mark must not change its question."""
    from pdfs import grid, text, write

    xs, ys = [40, 130, 240, 310, 380, 450, 520], [60, 90, 120, 150]
    ids = ["mid_1", "mid_2", "fin_1", "fin_2"]

    def sheet(rows):
        return grid(xs, ys[: len(rows) + 1]) + b"".join(text(x + 4, y + 18, w if "ا" > w[:1] else w[::-1], size=10) for y, row in zip(ys, rows) for x, w in zip(xs, row))

    one = [["Student ID", "Status", *ids], ["443800001", "active", "1", "2", "3", "4"], ["443800002", "active", "5", "6", "7", "8"]]
    two = [["443800003", "منسحب", "9", "10", "11", "12"], ["443800004", "منتظم", "13", "14", "15", "16"]]
    path = write(tmp_path / "list.pdf", sheet(one), sheet(two))
    assert [r[0] for t in _open(path).tables for r in _rows(t._tbl)] == ["Student ID", "443800001", "443800002", "443800003", "443800004"]
    assert [_rows(t._tbl)[-1][2:] for t in _open(path).tables] == [["13", "14", "15", "16"]]


@pytest.mark.parametrize("order", [lambda r: [*r[1:], r[0]], lambda r: r[::-1]])
def test_a_page_whose_columns_stand_in_another_order_is_refused(tmp_path, files, order):
    """Never put back by a guess: a mark under another question would go unseen."""
    course = load_course(files.course)
    rows = marks(course, lambda i, a: i.id)
    other = [order(r) for r in marks(course, lambda i, a: i.id)[1:]]
    with pytest.raises(InputError, match="columns do not stand under the headings"):
        load_roster(word(tmp_path / "m.docx", rows, other), course)


def test_a_problem_in_a_word_list_is_told_by_the_student_row(tmp_path, files):
    course = load_course(files.course)
    rows = marks(course, lambda i, a: i.id)
    rows[2][3] = 900
    with pytest.raises(InputError, match=r"m\.docx: row 3, under .*: must be between 0 and"):
        load_roster(word(tmp_path / "m.docx", rows), course)


@pytest.mark.parametrize("make", [lambda p, rows: book(p.with_suffix(".xlsx"), S=rows), lambda p, rows: word(p.with_suffix(".docx"), rows)])
def test_the_row_of_averages_is_not_a_student(tmp_path, files, make):
    course = load_course(files.course)
    rows = marks(course, lambda i, a: i.id)
    path = make(tmp_path / "m", [*rows, ["المتوسط", "", *rows[1][2:]], ["", "", *rows[1][2:]]])
    students, notes = load_roster(path, course)
    assert len(students) == 3 and "row 5 was left out: it has no student number." in notes
    assert student_numbers(path) == {"990001", "990002", "990003"}


def test_the_row_of_averages_in_a_list_of_names(tmp_path, files):
    course = load_course(files.course)
    students, _ = load_roster(book(tmp_path / "m.xlsx", S=[["Name"], ["Test Student 01"], ["Average"], ["المتوسط"]]), course)
    assert [s.name for s in students] == ["Test Student 01"]


def test_numbers_of_a_page_in_another_order_are_refused(tmp_path):
    path = word(tmp_path / "m.docx", [["Student ID", "Seat"], [990001, 1]], [[2, 990002]])
    with pytest.raises(InputError, match="columns do not stand under the headings"):
        student_numbers(path)
