"""What the window can ask for. The window itself is tested by Mateen's own self-test."""

import os
import time

import pytest
from conftest import gone
from docx import Document
from openpyxl import load_workbook
from test_check import ANSWERS, FILL, GOLDEN

from mateen.app import App
from mateen.inputs import load_course


@pytest.fixture
def app(files):
    app = App(engine="absent-engine")
    app._files.update(course=files.course, grades=files.grades)
    yield app
    app._close()


def finish(app):
    end = time.monotonic() + 30
    while app.status()["phase"] == "working":
        assert time.monotonic() < end, "still working"
        time.sleep(0.02)
    return app.status()


def test_the_page_can_call_only_these():
    assert {n for n in dir(App) if n[0] != "_"} == {
        "status", "pick", "start", "cancel", "open_file",
        "read", "review", "change", "add", "remove", "confirm", "approve", "template",
    }  # fmt: skip
    assert not [n for n in vars(App()) if n[0] != "_"]


def test_start_waits_for_both_files(files):
    app = App()
    assert not app.status()["ready"]
    app.start()
    assert app.status()["phase"] == "files"
    app._files.update(course=files.course, grades=files.grades)
    assert app.status()["ready"]


def test_page_sees_names_not_places(app, files):
    status = app.status()
    assert status["files"]["grades"] == files.grades.name
    assert str(files.grades.parent) not in repr(status)


def test_picking(files):
    app = App()
    app._ask = lambda kind: str(files.course)
    assert app.pick("course")["files"]["course"] == files.course.name
    app._ask = lambda kind: None  # cancelled: the earlier choice stays
    assert app.pick("course")["files"]["course"] == files.course.name
    app._ask = lambda kind: pytest.fail("asked for an unknown file")
    app.pick("../../etc/passwd")


def test_report_without_a_model(app, files):
    app.start()
    done = finish(app)
    assert done["phase"] == "done", done
    folder = files.grades.parent / "Mateen output"
    assert {p.name for p in folder.iterdir()} == set(done["outputs"])
    assert [n for n in done["outputs"] if n.endswith(".docx")] and "matrix.xlsx" in done["outputs"]
    assert "audit.json" in done["outputs"]


def test_second_run_leaves_the_first_alone(app, files):
    app.start()
    report = next(n for n in finish(app)["outputs"] if n.endswith(".docx"))
    edited = files.grades.parent / "Mateen output" / report
    edited.write_bytes(b"my own edits")
    app.start()
    assert finish(app)["phase"] == "done"
    assert edited.read_bytes() == b"my own edits"
    assert app.status()["folder"] == "Mateen output 2"
    Document(files.grades.parent / "Mateen output 2" / report)


def test_problems_are_listed_and_nothing_is_left(app, files):
    files.edit_course("weight = 40", "weight = 41")
    app.start()
    done = finish(app)
    assert done["phase"] == "failed" and any("not 100" in p for p in done["problems"])
    assert not (files.grades.parent / "Mateen output").exists()
    app.start()  # correct the file and go again
    assert finish(app)["phase"] == "failed"


def test_suggestions_go_to_their_own_file(app, fake):
    exe, model, log = fake()
    app._engine, app._files["model"] = str(exe), model
    app.start()
    done = finish(app)
    assert done["phase"] == "done" and "drafts.xlsx" in done["outputs"]
    assert gone(log()[0])


def test_report_survives_a_model_that_fails(app, fake):
    exe, model, _ = fake("crash")
    app._engine, app._files["model"] = str(exe), model
    app.start()
    done = finish(app)
    assert done["phase"] == "done" and "matrix.xlsx" in done["outputs"]
    assert any("bad model file" in n for n in done["notes"])


def test_report_survives_suggestions_that_cannot_be_saved(app, fake, monkeypatch):
    def full(*a):
        raise OSError("disk full")

    monkeypatch.setattr("mateen.app.write_drafts", full)
    exe, model, _ = fake()
    app._engine, app._files["model"] = str(exe), model
    app.start()
    done = finish(app)
    assert done["phase"] == "done" and not done["problems"] and any("disk full" in n for n in done["notes"])


@pytest.mark.parametrize("how", ["cancel", "_close"])
def test_stopping_stops_the_model(app, fake, how):
    exe, model, log = fake("hang")
    app._engine, app._files["model"] = str(exe), model
    app.start()
    end = time.monotonic() + 20
    while not (model.parent / "log.json.asked").exists():
        assert time.monotonic() < end
        time.sleep(0.02)
    getattr(app, how)()
    done = finish(app)
    assert gone(log()[0])
    assert done["phase"] == "done" and "matrix.xlsx" in done["outputs"]  # the report was already finished


def test_opens_only_its_own_outputs(app, monkeypatch):
    opened = []
    monkeypatch.setattr("mateen.app._open", opened.append)
    app.start()
    finish(app)
    app.open_file("matrix.xlsx")
    app.open_file("../grades.xlsx")
    app.open_file(os.path.abspath("/etc/passwd"))
    assert [p.name for p in opened] == ["matrix.xlsx"]


@pytest.fixture
def reading(tmp_path):
    """The window with the golden Word files chosen, in a folder of their own."""
    folder = tmp_path / "مقرر"
    folder.mkdir()
    for name in ("specification.docx", "questions.docx"):
        (folder / name).write_bytes((GOLDEN / name).read_bytes())
    app = App(engine="absent-engine")
    app._ask = lambda kind: [str(folder / "questions.docx")] if kind == "papers" else str(folder / "specification.docx")
    app.pick("specification")
    app.pick("papers")
    yield app, folder
    app._close()


def test_reading_opens_the_review(reading):
    app, folder = reading
    assert app.status()["files"]["papers"] == "questions.docx"
    app.read()
    status = finish(app)
    assert status["phase"] == "review" and not status["problems"], status
    assert status["files"]["course"] == "course.xlsx" and (folder / "course.xlsx").is_file()
    seen = app.review()
    assert len(seen["questions"]) == 14 and seen["notice"] == ""
    assert str(folder) not in repr((status, seen))


def test_reading_again_keeps_the_earlier_check(reading):
    app, folder = reading
    app.read()
    finish(app)
    before = (folder / "course.xlsx").read_bytes()
    app.read()
    assert finish(app)["files"]["course"] == "course 2.xlsx"
    assert (folder / "course.xlsx").read_bytes() == before


def test_a_paper_that_cannot_be_read(reading):
    app, folder = reading
    Document().save(folder / "questions.docx")
    app.read()
    status = finish(app)
    assert status["phase"] == "failed" and "questions.docx" in status["problems"][0]
    assert not (folder / "course.xlsx").exists()


def test_from_word_files_to_the_report(reading):
    app, folder = reading
    app.read()
    finish(app)
    assert app.approve()["approved"] is False and app.status()["problems"]
    for field, value in FILL.items():
        app.change("course", 0, field, str(value))
    for clo in app.review()["clos"]:
        app.change("clos", clo["row"], "target", ANSWERS["shown"]["clos"][clo["code"]][0])
    for q in app.review()["questions"]:
        app.change("questions", q["row"], "outcome", ANSWERS["item_clo"][q["item"]])
    app.change("course", 0, "checked", "yes")
    app.confirm([q["row"] for q in app.review()["questions"]])
    status = app.approve()
    assert status["approved"] and not status["problems"], status
    app.template()
    assert app.status()["files"]["grades"] == "grades.xlsx"
    assert load_workbook(folder / "grades.xlsx")["Grades"]["C1"].value == "quiz_1"
    (folder / "marks.xlsx").write_bytes((GOLDEN / "grades.xlsx").read_bytes())
    app._files["grades"] = folder / "marks.xlsx"
    app.start()
    assert finish(app)["phase"] == "done"
    app.change("questions", 2, "marks", "3")
    assert not app.status()["approved"]


def test_reading_with_a_model_that_answers_nonsense(reading, fake):
    app, _ = reading
    exe, model, log = fake()
    app._engine, app._files["model"] = str(exe), model
    app.read()
    assert finish(app)["phase"] == "review"
    assert all(q["outcome"] == "" for q in app.review()["questions"])
    assert gone(log()[0])


@pytest.mark.parametrize("mode", ["crash", "hang"])
def test_the_reading_survives_the_model(reading, fake, mode):
    app, _ = reading
    exe, model, log = fake(mode)
    app._engine, app._files["model"] = str(exe), model
    app.read()
    if mode == "hang":
        end = time.monotonic() + 20
        while not (model.parent / "log.json.asked").exists():
            assert time.monotonic() < end
            time.sleep(0.02)
        assert app.status()["step"] == "link" and app.status()["progress"] == [0, 14]
        app.cancel()
    status = finish(app)
    assert status["phase"] == "review" and len(app.review()["questions"]) == 14
    assert gone(log()[0])


def test_refusals_say_why_and_show_what_is_saved(reading):
    app, _ = reading
    app.read()
    finish(app)
    seen = app.change("questions", 2, "marks", "ten")
    assert seen["notice"] == "value" and seen["questions"][0]["marks"] == "10"


def test_an_edit_made_in_excel_is_not_lost(reading):
    app, folder = reading
    app.read()
    finish(app)
    app.review()
    wb = load_workbook(folder / "course.xlsx")
    wb["Questions"]["C3"] = 9
    wb.save(folder / "course.xlsx")
    seen = app.change("questions", 2, "marks", "3")
    assert seen["notice"] == "changed" and [q["marks"] for q in seen["questions"][:2]] == ["10", "9"]
    assert app.change("questions", 2, "marks", "3")["questions"][0]["marks"] == "3"


def test_a_file_open_in_excel(reading, monkeypatch):
    app, _ = reading
    app.read()
    finish(app)

    def locked(*a):
        raise PermissionError

    monkeypatch.setattr("mateen.review.os.replace", locked)
    assert app.change("questions", 2, "marks", "3")["notice"] == "locked"


def test_an_earlier_check_can_be_opened_again(reading):
    app, folder = reading
    app.read()
    finish(app)
    later = App()
    later._ask = lambda kind: str(folder / "course.xlsx")
    assert later.pick("course")["phase"] == "review"
    assert len(later.review()["questions"]) == 14


def test_a_toml_course_needs_no_review(app, files):
    app._ask = lambda kind: str(files.course)
    status = app.pick("course")
    assert status["phase"] == "files" and status["approved"]
    assert app.review() is None and app.change("questions", 2, "marks", "3") is None


def test_the_empty_grade_file_never_replaces_one(app, files):
    before = files.grades.read_bytes()
    app.approve()
    app.template()
    assert files.grades.read_bytes() == before and app.status()["files"]["grades"] == "grades 2.xlsx"
    assert load_course(files.course)


def test_a_change_takes_the_old_report_off_the_page(reading):
    app, _ = reading
    app.read()
    finish(app)
    app._phase, app._outputs = "done", ["matrix.xlsx"]
    app.review()
    app.change("questions", 2, "marks", "ten")  # refused: nothing changed
    assert app.status()["outputs"] == ["matrix.xlsx"]
    app.change("questions", 2, "marks", "3")
    assert app.status()["outputs"] == [] and app.status()["phase"] == "review"


def test_excel_has_the_file_open(reading):
    """Excel on a Mac does not lock the file, and its next save would undo ours."""
    app, folder = reading
    app.read()
    finish(app)
    before = (folder / "course.xlsx").read_bytes()
    (folder / "~$course.xlsx").write_bytes(b"")
    assert app.change("questions", 2, "marks", "3")["notice"] == "locked"
    assert (folder / "course.xlsx").read_bytes() == before


def test_a_new_course_drops_the_files_of_the_last_one(reading):
    """Two courses can share item names, so the old marks would pass every check."""
    app, _ = reading
    ask = app._ask
    app._ask = lambda kind: str(GOLDEN / "course.toml") if kind == "course" else str(GOLDEN / "grades.xlsx")
    for kind in ("grades", "drafts", "students"):
        app.pick(kind)
    app._ask = ask
    app.read()
    assert not {"grades", "drafts", "students"} & set(finish(app)["files"])
    app._ask = lambda kind: str(GOLDEN / "course.toml") if kind == "course" else str(GOLDEN / "grades.xlsx")
    app.pick("grades")
    assert "grades" not in app.pick("course")["files"]
