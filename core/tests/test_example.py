"""The example inside the app: whole, plainly invented, and never mixed with the work of the instructor."""

import json
import re
import shutil
import time
from fractions import Fraction

import pytest
from docx import Document
from test_check import ANSWERS, GOLDEN

from mateen.app import App, page
from mateen.inputs import load_course, load_grades
from mateen.survey import read_survey


@pytest.fixture
def app(tmp_path):
    made = App(engine="absent", memory=tmp_path / "home" / "s.json")
    yield made
    made._close()


def wait(app):
    end = time.monotonic() + 30
    while app.status()["phase"] == "working":
        assert time.monotonic() < end
        time.sleep(0.02)
    return app.status()


def yes_to_all(app):
    app.confirm([q["row"] for q in app.review()["questions"]])


def test_from_one_press_to_the_report(app):
    seen = app.example()
    assert seen["example"] and seen["phase"] == "review" and seen["check"] and seen["survey"] == "survey.xlsx" and "grades" in seen["waiting"]
    waiting = [q for q in app.review()["questions"] if not q["checked"]]
    assert len(waiting) == 2 and all(q["outcome"] for q in waiting)
    app.approve()
    assert not app.status()["approved"]  # as with a real course, Mateen does not go on without the yes
    yes_to_all(app)
    assert app.survey_take(True)["people"] == 32
    app.change("course", 0, "student_evaluation", app.survey_text(None, False, [0, 1, 2, 3, 4])["text"])
    assert app.approve()["files"]["grades"] == "grades.xlsx"
    app.start()
    done = wait(app)
    assert done["phase"] == "done" and not done["problems"]
    want = {code: shown[1] for code, shown in ANSWERS["shown"]["clos"].items()}
    assert {r["code"]: r["actual"].rstrip("%") for r in done["results"]} == {c: w.rstrip("%") for c, w in want.items()}
    assert {r["met"] for r in done["results"]} == {True, False}  # it shows both
    report = next(p for p in app._out.iterdir() if p.suffix == ".docx")
    said = "\n".join([p.text for p in Document(report).paragraphs] + [c.text for t in Document(report).tables for r in t.rows for c in r.cells])
    assert "invented example" in said and "(synthetic)" in said and "public holiday" in said and "32 students answered" in said


def test_it_is_the_course_of_the_known_answers(app):
    app.example()
    yes_to_all(app)
    got, want = load_course(app._files["course"]), load_course(GOLDEN / "course.toml")
    assert (got.assessments, got.clos, got.items, got.threshold) == (want.assessments, want.clos, want.items, Fraction(4, 5))
    assert load_grades(app._waiting["grades"], got)[0] == load_grades(GOLDEN / "grades.xlsx", want)[0]


def test_the_survey_has_no_name():
    from mateen.example import HERE

    seen = read_survey(HERE / "survey.xlsx")
    assert (seen.people, seen.scale, len(seen.lines)) == (32, 5, 5)


def test_the_files_in_the_app_do_not_change(app):
    from mateen.example import HERE

    before = {p.name: p.read_bytes() for p in HERE.iterdir() if p.suffix == ".xlsx"}
    app.example()
    app.change("course", 0, "title", "Another title")
    yes_to_all(app)
    assert before == {p.name: p.read_bytes() for p in HERE.iterdir() if p.suffix == ".xlsx"}
    assert app.example() and app.review()["course"]["title"]["value"] == "Database Systems (invented example)"


def test_its_invented_facts_are_not_offered_to_a_real_course(app, tmp_path):
    app._remember(course={"instructor": "A real one"})
    app.example()
    assert app.review()["usual"] == {}
    yes_to_all(app)
    assert app.approve()["approved"]
    assert json.loads((tmp_path / "home" / "s.json").read_text(encoding="utf-8"))["course"] == {"instructor": "A real one"}


def test_leaving_it_leaves_nothing(app):
    app.example()
    folder = app._files["course"].parent
    yes_to_all(app)
    app.approve()
    app.start()
    wait(app)
    seen = app.restart()
    assert not folder.exists() and not seen["example"] and not seen["files"] and not seen["waiting"] and not seen["survey"]


def test_a_real_course_takes_nothing_of_it(app, files):
    app.example()
    folder = app._files["course"].parent
    app._ask = lambda kind: str(files.course)
    seen = app.pick("course")
    assert not seen["example"] and seen["files"] == {"course": files.course.name} and not seen["waiting"] and not seen["survey"] and not folder.exists()


def test_a_real_specification_takes_nothing_of_it(app, tmp_path):
    shutil.copy(GOLDEN / "specification.docx", tmp_path)
    app.example()
    app._take([tmp_path / "specification.docx"])
    app.read()
    seen = wait(app)
    assert seen["phase"] == "review" and not seen["example"] and not seen["waiting"] and not seen["survey"]


def test_what_the_instructor_gave_stays_when_the_example_ends(app, files, tmp_path):
    shutil.copy(GOLDEN / "specification.docx", tmp_path)
    app.example()
    app._take([tmp_path / "specification.docx", files.grades])
    app.read()
    assert wait(app)["waiting"] == {"grades": files.grades.name}


def test_it_does_not_break_work_that_goes_on(app):
    app._phase = "working"
    assert not app.example()["example"]
    app._phase = "files"


def test_closing_removes_it(tmp_path):
    app = App(engine="absent", memory=tmp_path / "s.json")
    app.example()
    folder = app._files["course"].parent
    app._close()
    assert not folder.exists()


def test_the_page_says_that_it_is_invented():
    text = page()
    assert "مقرر وطلاب غير حقيقيين" in re.search(r'<div[^>]*id="isexample".*?</div></div>', text, re.DOTALL)[0]
    assert 'id="trygo"' in text and "example:true" in text[text.index("const TOUR=[") :]  # from the page, and at the end of the tour
