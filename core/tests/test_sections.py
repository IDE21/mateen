"""Several sections of one course in one report: everybody counted once, and each section still to be seen."""

import json
import time
from fractions import Fraction

import pytest
from conftest import GOLDEN_ROWS, HEADER
from docx import Document
from openpyxl import Workbook, load_workbook

from mateen.app import App
from mateen.cli import build, load, main
from mateen.model import InputError
from mateen.sections import Section, following

SECOND = [  # 1.1: one of three. 2.1: two of three
    ["T1", None, 20, 20, 30, 30],
    ["T2", None, 0, 20, 0, 30],
    ["T3", None, 0, 0, 0, 0],
    ["T4", "withdrawn"],
]
IDS = ["student_key", "status", "student_id", "m1", "m2", "f1", "f2"]


def book(path, rows, header=HEADER):
    wb = Workbook()
    wb.active.title = "Grades"
    for row in (header, *rows):
        wb.active.append(row)
    wb.save(path)
    return path


@pytest.fixture
def second(files):
    return Section("02", book(files.course.parent / "b.xlsx", SECOND))


def refused(files, *more):
    with pytest.raises(InputError) as e:
        load(files.course, files.grades, lambda t: None, more)
    return " ".join(e.value.problems)


def test_all_students_are_counted_together(files, second):
    one = load(files.course, files.grades, lambda t: None)[2]
    course, students, both = load(files.course, files.grades, lambda t: None, [second])
    assert [(c.achieved, c.counted) for c in one.clos] == [(3, 5), (4, 5)]
    assert [(c.achieved, c.counted) for c in both.clos] == [(4, 8), (6, 8)]  # of students, not the mean of two shares
    assert both.clos[0].actual == Fraction(1, 2)
    assert (both.started, both.completed) == (one.started + 4, one.completed + 3)
    assert course.section == "01, 02" and course.report.sections == 2
    assert {s.section for s in students} == {"01", "02"}


def test_one_section_stays_as_it_was(files):
    course, students, _ = load(files.course, files.grades, lambda t: None)
    assert course.section == "01" and course.report.sections is None and {s.section for s in students} == {""}


def test_the_same_code_in_two_sections_is_two_students(files, tmp_path):
    other = Section("02", book(tmp_path / "b.xlsx", [["S1", None, 1, 2, 3, 4], ["S2", None, 5, 6, 7, 8]]))
    assert load(files.course, files.grades, lambda t: None, [other])[2].started == len(GOLDEN_ROWS) + 2


def test_a_file_given_twice_is_refused(files, tmp_path):
    assert "same file" in refused(files, Section("02", files.grades))
    copy = book(tmp_path / "copy.xlsx", [*GOLDEN_ROWS[:-1], ["S9", None, 1, 1, 1, 1]])
    assert "copy.xlsx" in (said := refused(files, Section("02", copy))) and "same codes and marks" in said


def test_a_student_of_two_sections_is_refused_without_the_number(files, tmp_path):
    files.write_grades([["S1", None, "441234567", 1, 1, 1, 1], ["S2", None, "441234568", 1, 1, 1, 1]], IDS)
    other = Section("02", book(tmp_path / "b.xlsx", [["T1", None, "441234569", 2, 2, 2, 2], ["T2", None, "٤٤١٢٣٤٥٦٨", 2, 2, 2, 2]], IDS))
    said = refused(files, other)
    assert "b.xlsx Grades!C3" in said and "grades.xlsx Grades!C3" in said and "4412" not in said


def test_a_university_number_used_as_the_code_is_known_too(files, tmp_path):
    files.write_grades([["441234567", None, 1, 1, 1, 1], ["S2", None, 1, 2, 1, 1]])
    said = refused(files, Section("02", book(tmp_path / "b.xlsx", [["T1", None, 3, 3, 3, 3], ["441234567", "withdrawn"]])))
    assert "b.xlsx Grades!A3" in said and "4412" not in said


def test_section_names(files, second):
    for name in ("", " ", "01", " 01 "):
        assert "section" in refused(files, Section(name, second.path)).lower()
    assert [following(n) for n in ("01", "9", "09", "A", "M12", "٠١")] == ["02", "10", "10", "", "M13", "02"]


def test_the_number_of_sections(files, second):
    files.write_course(files.course.read_text() + "\n[report]\nsections = 1\n")
    assert "1 section" in refused(files, second)
    files.edit_course("sections = 1", "sections = 3")
    notes = []
    assert load(files.course, files.grades, notes.append, [second])[0].report.sections == 3
    assert any("3 sections" in n and "marks of 2" in n for n in notes)


def test_problems_of_every_file_come_together(files, tmp_path):
    files.write_grades([["S1", None, 99, 1, 1, 1]])
    said = refused(files, Section("02", book(tmp_path / "b.xlsx", [["T1", None, None, 1, 1, 1]])))
    assert "grades.xlsx Grades!C2" in said and "b.xlsx Grades!C2" in said


def test_the_files_that_are_made(files, second, tmp_path, recalc):
    out = tmp_path / "out"
    made = build(files.course, files.grades, out, None, lambda t: None, more=[second])
    report = Document(next(p for p in made if p.suffix == ".docx"))
    cells = {r.cells[0].text: r.cells[1].text for t in report.tables for r in t.rows}
    assert cells["Section"] == "01, 02" and cells["Number of Sections"] == "2"

    wb = recalc(out / "matrix.xlsx")
    rows = {r[0]: r[1:] for r in wb["Sections"].iter_rows(values_only=True) if r[0]}
    assert rows["01"][:3] == (5, pytest.approx(0.6), pytest.approx(0.8))
    assert rows["02"][:3] == (3, pytest.approx(1 / 3), pytest.approx(2 / 3))
    assert rows["All sections"][:3] == (8, pytest.approx(0.5), pytest.approx(0.75))
    keys = [r[0] for r in wb["Scores"].iter_rows(min_row=2, values_only=True)]
    assert "01 / S1" in keys and "02 / T1" in keys and len(keys) == len(GOLDEN_ROWS) + 4
    assert not any(isinstance(v, str) and v.startswith("#") for ws in wb for r in ws.iter_rows(values_only=True) for v in r)

    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    assert [i["name"] for i in audit["inputs"]] == ["course.toml", "grades.xlsx", "b.xlsx"]
    assert [(s["section"], s["file"], s["students_started"], s["students_completed"]) for s in audit["sections"]] == [("01", "grades.xlsx", 6, 4), ("02", "b.xlsx", 4, 3)]
    assert audit["clos"][0]["source_ranges"] == ["section 01: Grades!C2:C7", "section 01: Grades!E2:E7", "section 02: Grades!C2:C5", "section 02: Grades!E2:E5"]


def test_a_section_where_nobody_is_counted(files, tmp_path, recalc):
    other = Section("02", book(tmp_path / "b.xlsx", [["T1", "withdrawn"]]))
    build(files.course, files.grades, tmp_path / "out", None, lambda t: None, more=[other])
    rows = {r[0]: r[1:] for r in recalc(tmp_path / "out" / "matrix.xlsx")["Sections"].iter_rows(values_only=True) if r[0]}
    assert rows["02"][:3] == (0, "N/A", "N/A")


def test_from_the_command_line(files, second, tmp_path):
    out = tmp_path / "out"
    assert main(["build", str(files.course), str(files.grades), "--section", "02", str(second.path), "--out", str(out)]) == 0
    assert "Sections" in load_workbook(out / "matrix.xlsx").sheetnames


# --- In the window


@pytest.fixture
def app(files):
    made = App(engine="absent")
    made._files["course"] = files.course
    made.approve()
    made._put("grades", files.grades)
    yield made
    made._close()


def add(app, *paths):
    app._ask = lambda kind: [str(p) for p in paths]
    return app.pick("section")


def wait(app):
    end = time.monotonic() + 30
    while app.status()["phase"] == "working":
        assert time.monotonic() < end
        time.sleep(0.02)
    return app.status()


def test_adding_naming_and_leaving_out(app, files, second, tmp_path):
    assert app.status()["section"] == "01"
    third = book(tmp_path / "c.xlsx", [["U1", None, 20, 20, 30, 30]])
    assert add(app, second.path, third)["sections"] == [{"name": "02", "file": "b.xlsx"}, {"name": "03", "file": "c.xlsx"}]
    assert (app.section_name(1, " 07 "), app.section_name(0, "01"), app.section_name(0, "07"), app.section_name(0, ""), app.section_name(9, "x")) == ("", "twice", "twice", "value", "value")
    app.section_drop(0)
    assert app.status()["sections"] == [{"name": "07", "file": "c.xlsx"}] and second.path.exists()
    add(app, third, files.grades)
    assert len(app.status()["sections"]) == 1  # they are there already


def test_the_report_of_the_window(app, second):
    add(app, second.path)
    app.start()
    done = wait(app)
    assert done["phase"] == "done", done["problems"]
    first = done["results"][0]
    assert first["actual"] == "50.0%" and first["sections"] == [["01", "60.0%"], ["02", "33.3%"]]
    assert "Sections" in load_workbook(next(app._out.glob("*.xlsx"))).sheetnames


def test_one_section_shows_no_parts(app):
    app.start()
    assert "sections" not in wait(app)["results"][0]


def test_grade_files_given_together(app, files, second, tmp_path):
    app._take([files.grades, second.path])
    seen = app.status()
    assert seen["files"]["grades"] == "grades.xlsx" and [s["file"] for s in seen["sections"]] == ["b.xlsx"]


def test_grade_files_given_before_the_approval_wait_together(files, second):
    app = App(engine="absent")
    app._files["course"] = files.course
    app._take([files.grades, second.path])
    assert app.status()["waiting"] == {"grades": "grades.xlsx، b.xlsx"} and not app.status()["sections"]
    app.approve()
    assert app.status()["files"]["grades"] == "grades.xlsx" and app.status()["sections"] == [{"name": "02", "file": "b.xlsx"}]
    assert not app.status()["waiting"]
    app._close()


def own_list(path, marks):
    wb = Workbook()
    wb.active.append(["الاسم", "الرقم الجامعي", *(("Midterm Q1", "m2", "f1", "f2") if marks else ())])
    for n in range(1, 5):
        wb.active.append([f"طالب {n}", f"44{path.stem[-1]}00000{n}", *((n, n, n, n) if marks else ())])
    wb.save(path)
    return path


@pytest.mark.parametrize("marks", [True, False])
def test_a_list_of_the_instructor_becomes_the_file_of_the_section(app, tmp_path, marks):
    seen = add(app, own_list(tmp_path / "list2.xlsx", marks))
    assert len(seen["sections"]) == 1 and seen["sections"][0]["file"] == "grades-02.xlsx" and seen["files"]["grades"] == "grades.xlsx"
    assert not seen["problems"] and seen["madesections"] == ([] if marks else ["grades-02.xlsx"])
    rows = list(load_workbook(tmp_path / "grades-02.xlsx")["درجات متين"].iter_rows(min_row=2, values_only=True))
    assert sum(r[0] is not None for r in rows) == 4


def test_a_file_that_is_no_list_is_not_added(app, tmp_path):
    wb = Workbook()
    wb.active.append(["nothing", "here"])
    wb.save(tmp_path / "y.xlsx")
    seen = add(app, tmp_path / "y.xlsx")
    assert not seen["sections"] and "y.xlsx" in seen["problems"][0]


def test_another_course_has_no_section_of_this_one(app, files, second):
    add(app, second.path)
    app.restart()
    assert not app.status()["sections"]
    app._files["course"] = files.course
    app.approve()
    assert not app.status()["sections"]


def test_sheets_go_to_the_file_that_has_the_students(app, files, tmp_path, monkeypatch):
    files.write_grades([["S1", None, "441000001", None, None, None, None]], IDS)
    other = book(tmp_path / "b.xlsx", [["T1", None, "442000001", None, None, None, None]], IDS)
    add(app, other)
    monkeypatch.setattr(app, "_checkable", lambda: files.course)
    monkeypatch.setattr("mateen.app.review.view", lambda p: {"questions": []})
    monkeypatch.setattr("mateen.app.transfer.columns", lambda *a: [{"item": "m1"}])
    monkeypatch.setattr(app._sheets, "results", lambda: {"442000001": [Fraction(5)]})
    path, _, plan = app._grades("Midterm exam")
    assert path == other and plan.students == 1


def test_the_page_can_add_a_section():
    from mateen.app import page

    text = page()
    assert 'data-pick="section"' in text and "section_name" in text and "section_drop" in text
