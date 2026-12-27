"""The official form is the main thing Mateen makes, and each file says by its name what it is."""

import threading
from dataclasses import replace

import pytest
from docx import Document
from forms import make_form

from mateen.app import App
from mateen.cli import build
from mateen.inputs import load_course
from mateen.names import output_names

ENGLISH = {
    "form": "1 - Course report TP-154 (draft) - DS2221 - 01 - Data Structures.docx",
    "report": "2 - Mateen's own report (draft) - DS2221 - 01 - Data Structures.docx",
    "matrix": "3 - How each outcome was calculated.xlsx",
    "audit": "4 - Where each figure came from.json",
}


@pytest.fixture
def app(files):
    app = App(engine="absent-engine")
    app._new_course(files.course)
    app._files |= {"course": files.course, "grades": files.grades}
    yield app
    app._close()


def run(app, work):
    work()
    app._thread.join(30)
    assert app.status()["phase"] == "done", app.status()["problems"]
    return app.status()


def test_the_form_comes_first_and_names_are_plain(files):
    course = load_course(files.course)
    assert output_names(course, True) == ENGLISH
    without = output_names(course, False)
    assert list(without) == ["report", "matrix", "audit"] and without["report"].startswith("1 - ")


def test_an_arabic_course_has_arabic_names(files):
    course = load_course(files.course)
    course = replace(course, title="مبادئ الإدارة: مدخل/عام", clos=tuple(replace(c, text="يوضح المفاهيم الأساسية") for c in course.clos))
    names = output_names(course, True)
    assert names["form"] == "1 - تقرير المقرر TP-154 (مسودة) - DS2221 - 01 - مبادئ الإدارة مدخل عام.docx"
    assert names["matrix"] == "3 - حساب تحقق كل مخرج.xlsx"


def test_a_long_title_does_not_make_a_name_that_windows_refuses(files):
    course = replace(load_course(files.course), title="word " * 60)
    assert max(map(len, output_names(course, True).values())) < 130


def test_the_command_keeps_its_names_and_puts_the_form_first(files, tmp_path):
    made = build(files.course, files.grades, tmp_path / "out", None, form=make_form(tmp_path / "e.docx"))
    assert [p.name for p in made] == ["TP-154 draft - DataStructures-2221-01.docx", "DataStructures-2221-01.docx", "matrix.xlsx", "audit.json"]


def test_the_window_gives_the_form_first(app, tmp_path):
    app._files["form"] = make_form(tmp_path / "e.docx")
    seen = run(app, app.start)
    assert seen["outputs"] == list(ENGLISH.values()) and seen["kinds"] == {n: k for k, n in ENGLISH.items()}
    assert {p.name for p in app._out.iterdir()} == set(seen["outputs"])
    rows = {r["item"]: r["files"] for r in app.course_file_make()["rows"]}
    assert rows["report"] == [ENGLISH["form"].removeprefix("1 - ")] and rows["measurement"] == [ENGLISH["matrix"].removeprefix("3 - ")]


def test_the_form_can_be_given_after_the_work(app, tmp_path):
    seen = run(app, app.start)
    first = app._out
    assert "form" not in seen["kinds"].values() and app.fill()["outputs"] == seen["outputs"]  # no form yet: nothing happens
    app._files["form"] = make_form(tmp_path / "e.docx")
    after = run(app, app.fill)
    assert after["outputs"][0] == ENGLISH["form"] and "topics" in after["left"] and after["results"] == seen["results"]
    assert app._out != first and list(first.iterdir())  # what was made before stays
    assert app.course_file_make()["rows"]


def test_a_form_that_cannot_be_filled_leaves_the_report(app, tmp_path):
    seen = run(app, app.start)
    Document().save(tmp_path / "x.docx")
    app._files["form"] = tmp_path / "x.docx"
    after = run(app, app.fill)
    assert after["problems"] and after["outputs"] == seen["outputs"] and after["kinds"] == seen["kinds"] and after["folder"] == seen["folder"]


def test_nothing_is_filled_while_it_works(app, tmp_path):
    app._files["form"] = make_form(tmp_path / "e.docx")
    gate = threading.Event()
    app._go(lambda files: gate.wait(10))
    before = app._thread
    app.fill()
    assert app._thread is before
    gate.set()


def test_accepted_suggestions_go_into_the_form_that_comes_later(app, tmp_path, monkeypatch):
    run(app, app.start)
    given = []
    monkeypatch.setattr(app, "_build", lambda files, drafts: given.append(drafts) or (_ for _ in ()).throw(ValueError("stop")))
    app._drafts = tmp_path / "d.xlsx", dict(app._files)
    app._files["form"] = make_form(tmp_path / "e.docx")
    app.fill()
    app._thread.join(30)
    assert given == [tmp_path / "d.xlsx"] and app._drafts
