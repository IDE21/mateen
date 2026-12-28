"""The course file: one folder with everything a college asks for, and a checklist of what is still missing."""

import json
import time

import pytest
from conftest import GOLDEN_ROWS
from docx import Document
from openpyxl import load_workbook
from test_check import GOLDEN, fill, make

import mateen.app as window
from mateen.app import App
from mateen.coursefile import ITEMS, CourseFile
from mateen.report import BANNER, TODO


def wait(app):
    end = time.monotonic() + 30
    while app.status()["phase"] == "working":
        assert time.monotonic() < end
        time.sleep(0.02)
    return app.status()


@pytest.fixture
def app(files, tmp_path):
    made = App(engine="absent", memory=tmp_path / "home" / "s.json")
    made._files.update(course=files.course, grades=files.grades)
    yield made
    made._close()


@pytest.fixture
def done(app):
    app.approve()
    app.start()
    assert wait(app)["phase"] == "done"
    return app


@pytest.fixture
def folder(tmp_path):
    return CourseFile.begin(tmp_path, "DataStructures-2221-01", "Data Structures", "en", ("A", "F"), 14)


def rows(app):
    return {r["item"]: r for r in app.course_file()["rows"]}


def paper(path, *lines):
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(path)
    return path


def give(app, *paths):
    app._ask = lambda kind: [str(p) for p in paths]


# --- The folder and what stands in it


def test_nothing_before_there_is_a_report(app):
    seen = app.course_file()
    assert (seen["folder"], seen["rows"], seen["ready"]) == ("", [], False)
    assert app.course_file_make()["why"] == "report"


def test_the_report_makes_the_first_part_of_it(done, tmp_path):
    seen = done.course_file_make()
    assert seen["why"] == "" and seen["folder"] == "Course file DataStructures-2221-01"
    home = tmp_path / seen["folder"]
    status = {r["item"]: r["status"] for r in seen["rows"]}
    assert status["measurement"] == status["table"] == status["results"] == "there"
    assert status["specification"] == status["mid"] == status["cv"] == "none"
    assert (home / "11 Outcome measurement" / "How each outcome was calculated.xlsx").is_file()
    assert (home / "Checklist.docx").is_file()
    assert not list(home.rglob("audit.json"))
    assert str(tmp_path) not in json.dumps(seen)  # names, never places


def test_a_report_with_places_left_is_not_finished(done, tmp_path):
    done.course_file_make()
    row = rows(done)["report"]
    assert (row["status"], row["why"]) == ("part", "draft")  # Mateen's draft is not the official form
    official = paper(tmp_path / "official.docx", "Course report", TODO)
    give(done, official)
    done.course_file_add("report")
    assert rows(done)["report"]["why"] == "blank"
    home = done._course_file.folder / "02 Course report"
    paper(home / "official.docx", "Course report", "Everything is written")
    assert rows(done)["report"]["status"] == "there"  # looked at again after an edit


def test_what_the_instructor_puts_in_by_hand_counts(folder):
    (folder.folder / "03 Exams" / "midterm.pdf").write_bytes(b"x")
    (folder.folder / "03 Exams" / "~$midterm.docx").write_bytes(b"x")
    (folder.folder / "04 Model answers" / ".DS_Store").write_bytes(b"x")
    seen = {r["item"]: r for r in folder.look()}
    assert (seen["exams"]["status"], seen["exams"]["files"]) == ("there", ["midterm.pdf"])
    assert seen["answers"]["status"] == "none"
    (folder.folder / "03 Exams" / "midterm.pdf").unlink()
    assert {r["item"]: r["status"] for r in folder.look()}["exams"] == "none"


def test_an_earlier_folder_is_never_used_again(tmp_path):
    one, two = (CourseFile.begin(tmp_path, "A-1-01", "A", "en", (), 1) for _ in range(2))
    assert one.folder != two.folder


# --- Files of the instructor


def test_samples_are_named_by_grade_and_not_by_student(folder, tmp_path):
    a, b = tmp_path / "Ahmad 443000001.pdf", tmp_path / "Sara.JPG"
    a.write_bytes(b"one")
    b.write_bytes(b"two")
    assert folder.add("mid", [a, b], "A") == ""
    assert folder.add("mid", [a], "F") == "twice"  # the same paper again, and the instructor hears of it
    row = next(r for r in folder.look() if r["item"] == "mid")
    assert row["files"] == ["DataStructures-2221-01-A-MidExam.jpg", "DataStructures-2221-01-A-MidExam.pdf"]
    assert (row["status"], row["has"], row["lack"]) == ("part", ["A"], ["F"])
    assert a.is_file()  # a copy: the instructor's own file stays
    (tmp_path / "c.pdf").write_bytes(b"three")
    folder.add("mid", [tmp_path / "c.pdf"], "F")
    assert next(r for r in folder.look() if r["item"] == "mid")["status"] == "there"


def test_a_grade_that_nobody_got_is_not_asked_for(done):
    done.course_file_make()
    row = rows(done)["mid"]
    course, students, results = done._told
    got = {g[0] for g, n in results.distribution.items() if n and g.rstrip("+") in "ABCDF"}
    assert set(row["lack"]) == got and got < set("ABCDF")


def test_a_tenth_of_the_students_for_homework(folder):
    assert next(r for r in folder.look() if r["item"] == "homework")["want"] == 2  # 14 students


def test_projects_have_no_grade_and_lose_their_name(folder, tmp_path):
    (tmp_path / "Ahmad.zip").write_bytes(b"x")
    folder.add("work", [tmp_path / "Ahmad.zip"])
    assert next(r for r in folder.look() if r["item"] == "work")["files"] == ["DataStructures-2221-01-Project.zip"]


@pytest.mark.parametrize("item, grade", [("mid", ""), ("mid", "Z"), ("mid", "../x"), ("nothing", ""), (3, ""), ("cv", "A")])
def test_only_known_places(folder, tmp_path, item, grade):
    (tmp_path / "x.pdf").write_bytes(b"x")
    assert folder.add(item, [tmp_path / "x.pdf"], grade) == "value"


def test_not_needed(folder, tmp_path):
    folder.skip("mid", True)
    assert next(r for r in folder.look() if r["item"] == "mid")["status"] == "skip"
    (tmp_path / "x.pdf").write_bytes(b"x")
    folder.add("mid", [tmp_path / "x.pdf"], "A")
    assert next(r for r in folder.look() if r["item"] == "mid")["status"] == "part"  # a file says more
    folder.skip("cv", True)
    folder.skip("cv", False)
    assert next(r for r in folder.look() if r["item"] == "cv")["status"] == "none"


# --- Made again after a change


def test_made_again_it_replaces_only_what_nobody_touched(done, files):
    done.course_file_make()
    home = done._course_file.folder
    draft = next((home / "02 Course report").iterdir())
    before = (home / "11 Outcome measurement" / "How each outcome was calculated.xlsx").read_bytes()
    paper(draft, "My own words")
    files.write_grades([[*GOLDEN_ROWS[1][:2], 0, 0, 0, 0], *GOLDEN_ROWS[2:]])
    done.start()
    wait(done)
    seen = done.course_file_make()
    assert seen["folder"] == home.name  # the same course, the same folder
    assert Document(draft).paragraphs[0].text == "My own words"
    assert len(list((home / "02 Course report").iterdir())) == 2 and seen["kept"] == [draft.name]
    assert [p.name for p in (home / "11 Outcome measurement").iterdir()] == ["How each outcome was calculated.xlsx"]
    assert (home / "11 Outcome measurement" / "How each outcome was calculated.xlsx").read_bytes() != before
    again = done.course_file_make()
    assert again["kept"] == [] and len(list((home / "02 Course report").iterdir())) == 2  # nothing new to give


def test_the_official_form_takes_the_place_of_the_draft(done):
    done.course_file_make()
    paper(done._out / "TP-154 draft - x.docx", "Official", "[To be completed by the instructor]")
    done._outputs["TP-154 draft - x.docx"] = "form"
    row = {r["item"]: r for r in done.course_file_make()["rows"]}["report"]
    assert row["files"] == ["TP-154 draft - x.docx"] and row["why"] == "blank"


def test_a_locked_file_is_told(done, monkeypatch):
    def locked(*a):
        raise PermissionError

    monkeypatch.setattr("mateen.coursefile.save_new", locked)
    assert done.course_file_make()["why"] == "locked"


# --- What Mateen writes for it


def test_the_specification_table(done, recalc):
    done.course_file_make()
    wb = recalc(done._course_file.folder / "05 Exam specification table" / "Exam specification table.xlsx")
    got = {r[0]: r for r in wb["Table"].iter_rows(values_only=True) if r[0]}
    assert got["Outcome"][2:4] == ("Midterm exam", "Final exam")
    assert got["1.1"][2:4] == (20, 30) and got["1.1"][4] == pytest.approx(0.5)  # half of 40 and half of 60
    assert got["Total marks"][2:4] == (40, 60) and got["Total marks"][4] == pytest.approx(1)
    assert [r[0] for r in wb["Questions"].iter_rows(min_row=2, values_only=True)] == ["m1", "m2", "f1", "f2"]
    assert wb["Questions"]["D2"].alignment.horizontal == "center"  # not against the mark beside it


def test_the_results_of_each_section(files, app, recalc):
    from test_sections import SECOND, book

    app.approve()
    app._add_section(book(files.course.parent / "b.xlsx", SECOND))
    app.start()
    wait(app)
    app.course_file_make()
    ws = recalc(app._course_file.folder / "10 Student results" / "Student results.xlsx")["Results"]
    got = {r[0]: r[1:] for r in ws.iter_rows(values_only=True) if r[0]}
    assert got["Started the course"][0::2] == (6, 4, 10)
    assert got["Withdrawn"][0::2] == (1, 1, 2) and got["Withdrawn"][5] == pytest.approx(0.2)
    assert not [v for r in ws.iter_rows(values_only=True) for v in r if str(v).startswith("S1")]  # no student


def test_text_that_looks_like_a_formula_stays_text(files, app):
    files.edit_course('name = "Midterm exam"', 'name = "=1+1"')
    app.approve()
    app.start()
    wait(app)
    app.course_file_make()
    wb = load_workbook(app._course_file.folder / "05 Exam specification table" / "Exam specification table.xlsx")
    assert [c.data_type for r in wb["Table"].iter_rows() for c in r if c.value == "=1+1"] == ["s"]


def test_the_checklist_says_what_is_missing(folder):
    folder.skip("work", True)
    folder.look()
    doc = Document(folder.folder / "Checklist.docx")
    said = {r.cells[1].text: r.cells[2].text for r in doc.tables[-1].rows}
    assert said["Midterm exam: samples of student answers"] == "Missing"
    assert said["Samples of projects and activities"] == "Not required"
    assert BANNER not in "".join(p.text for p in doc.paragraphs)


def test_an_arabic_course_gets_an_arabic_checklist(tmp_path):
    made = CourseFile.begin(tmp_path, "A-1-01", "قواعد البيانات", "ar", (), 1)
    made.look()
    doc = Document(made.folder / "Checklist.docx")
    assert "توصيف المقرر" in [r.cells[1].text for r in doc.tables[-1].rows]
    assert "bidiVisual" in doc.tables[-1]._tbl.xml


def test_a_checklist_with_notes_of_the_instructor_stays(folder):
    folder.look()
    mine = folder.folder / "Checklist.docx"
    paper(mine, "My note")
    folder.look()
    assert not (folder.folder / "Checklist 2.docx").exists()  # nothing changed, nothing written
    folder.skip("cv", True)
    folder.look()
    assert Document(mine).paragraphs[0].text == "My note" and (folder.folder / "Checklist 2.docx").exists()


# --- What came from the instructor's files


def test_the_files_that_were_read_go_in(tmp_path, monkeypatch):
    spec, exam = paper(tmp_path / "spec.docx", "Specification"), paper(tmp_path / "mid.docx", "Q1")
    make(tmp_path / "course.xlsx")
    fill(tmp_path / "course.xlsx")
    app = App(engine="absent")
    app._new_course(tmp_path / "course.xlsx")
    app._sources = (spec, [exam])
    app.approve()
    app._files["grades"] = GOLDEN / "grades.xlsx"
    app._files["grades"] = tmp_path / "grades.xlsx"
    (tmp_path / "grades.xlsx").write_bytes((GOLDEN / "grades.xlsx").read_bytes())
    app.start()
    wait(app)
    seen = {r["item"]: r for r in app.course_file_make()["rows"]}
    assert seen["specification"]["files"] == ["spec.docx"] and seen["exams"]["files"] == ["mid.docx"]
    app._new_course(tmp_path / "course.xlsx")
    assert app._sources == (None, [])  # nothing of it reaches the next course


def test_an_exam_of_another_course_stays_out(done, tmp_path):
    done._exam.saved = {"paper": paper(tmp_path / "Exam.docx", "Q"), "key": paper(tmp_path / "Exam answers.docx", "A")}
    done._exam.rows = lambda: [{"text": "A question of physics", "marks": 1, "outcome": "", "source": "Mateen exam, question 1"}]
    seen = {r["item"]: r for r in done.course_file_make()["rows"]}
    assert seen["exams"]["status"] == seen["answers"]["status"] == "none"


def test_the_exam_mateen_made_goes_in_with_its_answers(done, tmp_path, monkeypatch):
    done._exam.saved = {"paper": paper(tmp_path / "Exam.docx", "Q"), "key": paper(tmp_path / "Exam answers.docx", "A")}
    done._exam.rows = lambda: [{"text": "What is a join?", "marks": 1, "outcome": "", "source": "Mateen exam, question 1"}]
    monkeypatch.setattr(App, "_question_texts", lambda self: {"What is a join?", "Another"})
    seen = {r["item"]: r for r in done.course_file_make()["rows"]}
    assert seen["exams"]["files"] == ["Exam.docx"] and seen["answers"]["files"] == ["Exam answers.docx"]


# --- Between one day and the next


def test_the_folder_is_known_after_a_restart(done, tmp_path):
    done.course_file_make()
    done.course_file_skip("cv", True)
    later = App(engine="absent", memory=tmp_path / "home" / "s.json")
    seen = later.course_file()
    assert seen["folder"] == "Course file DataStructures-2221-01" and not seen["ready"]
    assert {r["item"]: r["status"] for r in seen["rows"]}["cv"] == "skip"
    (tmp_path / "cv.pdf").write_bytes(b"x")
    give(later, tmp_path / "cv.pdf")
    later.course_file_add("cv")
    assert rows(later)["cv"]["status"] == "there"
    later._close()


def test_a_folder_that_was_moved_away(done, tmp_path):
    done.course_file_make()
    done._course_file.folder.rename(tmp_path / "moved")
    seen = done.course_file()
    assert seen["folder"] == "" and seen["rows"] == []
    assert done.course_file_make()["folder"] == "Course file DataStructures-2221-01"


def test_a_memory_that_was_damaged(tmp_path):
    (tmp_path / "s.json").write_text(json.dumps({"coursefiles": [{"folder": 3}, "x"]}))
    app = App(engine="absent", memory=tmp_path / "s.json")
    assert app.course_file()["folder"] == ""
    app._close()


def test_the_example_leaves_nothing_behind(tmp_path):
    app = App(engine="absent", memory=tmp_path / "s.json")
    app.example()
    app.confirm([q["row"] for q in app.review()["questions"]])
    app.approve()
    app.start()
    wait(app)
    folder = app.course_file_make()["folder"]
    kept = tmp_path / "s.json"
    assert folder and not (kept.exists() and "coursefiles" in kept.read_text())
    app.restart()
    assert app.course_file()["folder"] == ""
    app._close()


def test_opening_it(done, monkeypatch):
    opened = []
    monkeypatch.setattr(window, "_open", opened.append)
    done.course_file_make()
    done.open_file("coursefile")
    done.open_file("coursefile_table")
    done.open_file("coursefile_cv")  # not there yet
    done.open_file("coursefile_../..")
    home = done._course_file.folder
    assert opened == [home, home / "05 Exam specification table", home / "13 Instructor CV"]


def test_the_page_knows_every_item():
    text = window.page()
    for item in ITEMS:
        assert f"{item.key}:" in text.split("const ITEM=")[1].split("};")[0], item.key
