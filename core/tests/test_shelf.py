"""The courses that Mateen remembers, the files one by one, undo, and the instructor's yes on the report."""

import json
import threading
import time

import pytest
from openpyxl import load_workbook
from test_app import ANSWERS, FILL, GOLDEN, finish

from mateen import app as app_module
from mateen.app import App


@pytest.fixture
def desk(tmp_path):
    """A window that remembers, with the golden files in a folder of their own."""
    folder = tmp_path / "مقرر"
    folder.mkdir()
    for name in ("specification.docx", "questions.docx", "grades.xlsx"):
        (folder / name).write_bytes((GOLDEN / name).read_bytes())
    opened = []

    def new():
        app = App(engine="absent-engine", memory=tmp_path / "home" / "s.json")
        opened.append(app)
        return app

    yield new, folder
    for app in opened:
        app._close()


def read(app, folder):
    app._take([folder / "specification.docx", folder / "questions.docx"])
    app.read()
    assert finish(app)["phase"] == "review"


def check(app):
    for field, value in FILL.items():
        app.change("course", 0, field, str(value))
    for clo in app.review()["clos"]:
        app.change("clos", clo["row"], "target", ANSWERS["shown"]["clos"][clo["code"]][0])
    for q in app.review()["questions"]:
        app.change("questions", q["row"], "outcome", ANSWERS["item_clo"][q["item"]])
    app.change("course", 0, "checked", "yes")
    app.confirm([q["row"] for q in app.review()["questions"]])
    assert app.approve()["approved"]


def report(app, folder):
    app._files["grades"] = folder / "grades.xlsx"
    app._note()
    app.start()
    assert finish(app)["phase"] == "done"


# --- The list of courses


def test_a_course_is_there_the_next_time(desk):
    new, folder = desk
    app = new()
    assert app.courses() == []
    read(app, folder)
    [seen] = app.courses()
    assert (seen["step"], seen["here"], seen["open"]) == ("check", True, 14) and seen["code"] and seen["title"]
    assert str(folder) not in json.dumps(seen, ensure_ascii=False)
    [again] = new().courses()
    assert again["title"] == seen["title"] and again["step"] == "check"


def test_opening_it_again_goes_on_where_it_stood(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    check(app)
    assert app.courses()[0]["step"] == "marks"
    report(app, folder)
    assert app.courses()[0]["step"] == "results"
    first = app.status()
    other = new()
    status = other.open_course(other.courses()[0]["id"])
    assert (status["phase"], status["approved"]) == ("done", True)
    assert status["outputs"] == first["outputs"] and status["results"] == first["results"] and status["folder"] == first["folder"]
    assert status["files"]["specification"] == "specification.docx" and status["files"]["papers"] == "questions.docx"


def test_who_sees_the_end_finds_the_report_in_the_list(desk, monkeypatch):
    """Keeping takes a moment on a slow computer. The end is told after it."""
    new, folder = desk
    app = new()
    read(app, folder)
    check(app)
    keep = App._remember
    monkeypatch.setattr(App, "_remember", lambda self, **kept: (time.sleep(0.3), keep(self, **kept)))
    report(app, folder)
    assert app.courses()[0]["step"] == "results"


def test_the_settings_are_not_read_while_they_are_replaced(desk, monkeypatch):
    """Windows refuses to replace a file that is open, and then the course would not be kept."""
    new, folder = desk
    app = new()
    read(app, folder)
    inside, seen = threading.Event(), []
    save = app_module.save_own

    def slow(path, write):
        inside.set()
        time.sleep(0.2)
        save(path, write)
        seen.append("kept")

    monkeypatch.setattr(app_module, "save_own", slow)
    keeping = threading.Thread(target=lambda: app._remember(x=1))
    keeping.start()
    inside.wait(5)
    app.courses()
    seen.append("read")
    keeping.join()
    assert seen == ["kept", "read"]


def test_a_check_changed_in_excel_meanwhile_is_not_approved(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    check(app)
    book = load_workbook(folder / "course.xlsx")
    book.save(folder / "course.xlsx")
    other = new()
    status = other.open_course(other.courses()[0]["id"])
    assert status["phase"] == "review" and not status["approved"]


def test_marks_changed_meanwhile_leave_no_old_results(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    check(app)
    report(app, folder)
    book = load_workbook(folder / "grades.xlsx")
    book.save(folder / "grades.xlsx")
    other = new()
    status = other.open_course(other.courses()[0]["id"])
    assert status["phase"] == "review" and status["approved"] and not status["results"] and status["files"]["grades"] == "grades.xlsx"


def test_a_course_whose_file_was_taken_away_says_so_and_can_be_forgotten(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    (folder / "course.xlsx").unlink()
    other = new()
    [seen] = other.courses()
    assert not seen["here"]
    assert not other.open_course(seen["id"])["check"]
    assert other.forget_course(seen["id"]) == [] and new().courses() == []


def test_the_example_and_the_students_are_not_remembered(desk, tmp_path):
    new, folder = desk
    app = new()
    app.example()
    app.review()
    assert app.courses() == []
    app = new()
    read(app, folder)
    check(app)
    report(app, folder)
    kept = (tmp_path / "home" / "s.json").read_text(encoding="utf-8")
    keys = [str(r[0].value) for r in load_workbook(folder / "grades.xlsx").worksheets[0].iter_rows(min_row=2) if r[0].value]
    assert not any(f'"{k}"' in kept for k in keys)


def test_a_damaged_list_is_no_list(tmp_path):
    (tmp_path / "s.json").write_text('{"courses": [1, {"path": 5}, {"path": "/x/course.xlsx"}, null]}', encoding="utf-8")
    app = App(engine="absent-engine", memory=tmp_path / "s.json")
    assert [c["here"] for c in app.courses()] == [False]
    app._close()


# --- The files, one by one


def test_each_file_has_its_row_and_what_was_found_in_it(desk):
    new, folder = desk
    app = new()
    app._take([folder / "specification.docx", folder / "questions.docx"])
    spec, paper = app.status()["given"]
    assert (spec["kind"], spec["name"], spec["outcomes"], spec["why"]) == ("specification", "specification.docx", len(ANSWERS["shown"]["clos"]), "")
    assert all(a["weight"] for a in spec["assessments"])
    assert (paper["kind"], paper["questions"]) == ("paper", 14)


def test_a_file_can_be_taken_out_or_called_something_else(desk):
    new, folder = desk
    app = new()
    app._take([folder / "specification.docx", folder / "questions.docx"])
    paper = app.status()["given"][1]["id"]
    assert "papers" not in app.file_drop(paper)["files"]
    app._take([folder / "questions.docx"])
    paper = app.status()["given"][1]["id"]
    status = app.file_kind(paper, "specification")  # there is only one, so the other one steps aside
    assert status["files"]["specification"] == "questions.docx" and "papers" not in status["files"]
    assert app.file_kind(paper, "nonsense")["files"] == status["files"]
    assert (folder / "questions.docx").exists() and (folder / "specification.docx").exists()


def test_the_instructor_says_which_assessment_a_paper_is(desk):
    new, folder = desk
    app = new()
    app._take([folder / "specification.docx", folder / "questions.docx"])
    spec, paper = app.status()["given"]
    name = spec["assessments"][-1]["name"]
    app.file_assessment(paper["id"], name)
    assert app.status()["given"][1]["assessment"] == [name]
    app.read()
    finish(app)
    assert {q["assessment"] for q in app.review()["questions"] if q["source"].startswith("questions.docx")} == {name}
    assert app.file_assessment(paper["id"], "no such thing")["given"][1]["assessment"] == [name]


# --- Undo


def test_undo_gives_back_what_stood_there(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    before = app.review()
    assert app.status()["undo"] == 0
    q = before["questions"][0]
    app.settle(q["row"], before["clos"][0]["code"])
    app.remove("questions", before["questions"][5]["row"])
    assert app.status()["undo"] == 2 and len(app.review()["questions"]) == 13
    assert len(app.undo()["questions"]) == 14
    seen = app.undo()
    assert [x["outcome"] for x in seen["questions"]] == [x["outcome"] for x in before["questions"]] and app.status()["undo"] == 0
    assert app.undo()["notice"] == ""


def test_a_refused_change_leaves_nothing_to_undo(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    assert app.change("clos", app.review()["clos"][0]["row"], "target", "كثير")["notice"] == "value"
    assert app.status()["undo"] == 0


def test_undo_does_not_run_over_what_was_done_in_excel(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    app.change("course", 0, "code", "X1")
    book = load_workbook(folder / "course.xlsx")
    book["Course"]["C2"] = "In Excel"
    book.save(folder / "course.xlsx")
    assert app.undo()["notice"] == "changed" and app.status()["undo"] == 0


def test_choosing_an_outcome_confirms_the_question_at_once(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    seen = app.review()
    q = next(q for q in seen["questions"] if q["marks"] and q["assessment"])
    after = next(x for x in app.settle(q["row"], seen["clos"][1]["code"])["questions"] if x["row"] == q["row"])
    assert after["outcome"] == seen["clos"][1]["code"] and after["checked"]
    assert app.settle(q["row"], "9.9")["notice"] == "value"


def test_one_target_for_all(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    assert {c["target"] for c in app.targets("75")["clos"]} == {"75%"} and app.status()["undo"] == 1
    assert app.targets("كثير")["notice"] == "value"


def test_what_the_instructor_changed_from_the_first_reading(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    seen = app.review()
    codes = [c["code"] for c in seen["clos"]]
    q = seen["questions"][0]
    app._first[app._sign_of(q)] = codes[0]
    app.change("questions", q["row"], "outcome", codes[1])
    assert app.review()["questions"][0]["first"] == codes[0]
    app.change("questions", q["row"], "outcome", codes[0])
    assert app.review()["questions"][0]["first"] == ""


# --- The marks and the report


def test_wrong_cells_are_told_and_corrected_here(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    check(app)
    path = folder / "grades.xlsx"
    book = load_workbook(path)
    ws = book.worksheets[0]
    ws.cell(3, next(c.column for c in ws[1] if c.value == "quiz_1")).value = 999
    book.save(path)
    app._files["grades"] = path
    [seen] = app.marks()
    [cell] = seen["cells"]
    assert (cell["kind"], cell["value"]) == ("range", "999")
    assert app.mend(0, {f"{cell['sheet']}!{cell['place']}": "10"})["why"] == ""
    assert app.marks()[0]["cells"] == [] and app.marks()[0]["students"]
    assert app.mend(7, {})["why"] == "value"


def test_the_report_waits_for_the_yes_and_a_new_one_asks_again(desk):
    new, folder = desk
    app = new()
    read(app, folder)
    assert not app.sign(True)["signed"]
    check(app)
    report(app, folder)
    assert not app.status()["signed"] and app.sign(True)["signed"] and app.courses()[0]["step"] == "done"
    other = new()
    assert other.open_course(other.courses()[0]["id"])["signed"]
    assert not app.sign(False)["signed"]
    app.sign(True)
    app.start()
    assert not finish(app)["signed"]


def test_an_outcome_tells_how_each_question_went(files):
    app = App(engine="absent-engine")
    app._files.update(course=files.course, grades=files.grades)
    app.start()
    first = finish(app)["results"][0]
    app._close()
    assert [(q["item"], q["share"]) for q in first["items"]] == [("m1", "63.8%"), ("f1", "88.0%")]  # S5 is excused from m1, S4 was absent


def test_settings_are_whole_or_as_they_were(desk, tmp_path, monkeypatch):
    new, folder = desk
    app = new()
    app._remember(a=1)
    monkeypatch.setattr("mateen.files.os.fsync", lambda f: (_ for _ in ()).throw(OSError()))
    app._remember(a=2)
    assert json.loads((tmp_path / "home" / "s.json").read_text(encoding="utf-8"))["a"] == 1
