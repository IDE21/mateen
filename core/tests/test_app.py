"""What the window can ask for. The window itself is tested by Mateen's own self-test."""

import os
import time

import pytest
from conftest import gone
from docx import Document

from mateen.app import App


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
    assert {n for n in dir(App) if n[0] != "_"} == {"status", "pick", "start", "cancel", "open_file"}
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
