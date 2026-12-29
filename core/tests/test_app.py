"""What the window can ask for. The window itself is tested by Mateen's own self-test."""

import ast
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import gone
from docx import Document
from openpyxl import load_workbook
from test_check import ANSWERS, FILL, GOLDEN

import mateen.app
from mateen import chat
from mateen.app import App, page, read_files
from mateen.chat import BUSY, NO_MODEL, SITE, TROUBLE
from mateen.engine import EngineError
from mateen.inputs import load_course
from mateen.model import InputError


@pytest.fixture
def app(files):
    app = App(engine="absent-engine")
    app._files.update(course=files.course, grades=files.grades)
    yield app
    app._close()


def finish(app):
    end = time.monotonic() + 30
    while app.status()["phase"] == "working" or app.status()["linking"]:
        assert time.monotonic() < end, "still working"
        time.sleep(0.02)
    return app.status()


def test_the_page_can_call_only_these():
    assert {n for n in dir(App) if n[0] != "_"} == {
        "status", "pick", "marks", "fill", "start", "cancel", "open_file",
        "read", "review", "change", "add", "remove", "confirm", "approve", "template",
        "suggestions", "decide", "finish", "usual", "restart", "get_model", "stop_getting", "look_for_updates", "update",
        "talk", "site",
        "hand_paper", "hand_read", "hand_stop", "hand_approve", "hand_clear", "hand_get", "hand_stop_getting",
        "mark_key", "mark_suggest", "mark_start", "mark_paper", "mark_approve", "mark_stop",
        "sheet_make", "sheets_paper", "sheets_key", "sheets_key_from", "sheets_mark", "sheets_approve", "sheets_approve_clear",
        "sheets_from_exam", "sheets_grades", "sheets_grades_save", "sheets_drop", "sheets_stop", "sheets_clear",
        "exam_write", "exam_approve", "exam_reopen", "exam_drop", "exam_drop_file", "exam_save", "exam_to_course", "exam_stop", "exam_clear",
        "last_take", "last_drop", "cover_rest", "survey_take", "survey_text", "form_drop",
        "bank", "bank_put", "bank_take", "bank_drop", "tour_seen", "rate", "rate_later", "example", "section_name", "section_drop",
        "course_file", "course_file_make", "course_file_add", "course_file_skip",
        "courses", "open_course", "forget_course", "file_drop", "file_kind", "file_assessment", "settle", "targets", "undo", "mend", "sign", "sheet_look", "sheets_crop",
        "own_assess", "own_outcome", "own_link", "own_stop", "own_clear", "own_earlier_clear",
    }  # fmt: skip
    assert not [n for n in vars(App()) if n[0] != "_"]


def test_mateen_opens_with_its_name_and_its_developer_for_five_seconds():
    text = page()
    splash = re.search(r'<div id="splash".*?</div>', text, re.DOTALL)[0]
    assert "متين" in splash and splash.index("تم تطويره من قبل عناد الروقي") < splash.index("Developed by Enad Alruqi")
    assert int(re.search(r"const SPLASH=(\d+)", text)[1]) >= 5000
    assert "prefers-reduced-motion:reduce" in text and "{{" not in text


def test_no_name_of_the_page_is_one_the_browser_keeps_for_itself():
    """Node knows none of them, and in the window the whole script would stop at the first."""
    script = re.search(r"<script>(.*)</script>", page(), re.DOTALL)[1]
    assert not re.findall(r"^(?:const|let|function|class) (?:[^=;(\n]*,)?\s*(top|window|document|location)\b", script, re.MULTILINE)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_script_of_the_page_can_be_read(tmp_path):
    """One lost bracket leaves an empty window, and nothing else here would notice."""
    script = tmp_path / "page.js"
    script.write_text(re.search(r"<script>(.*)</script>", page(), re.DOTALL)[1], encoding="utf-8")
    done = subprocess.run(["node", "--check", str(script)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr[-300:]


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
    assert [n for n in done["outputs"] if n.endswith(".docx")] and "matrix" in done["kinds"].values()
    assert "audit" in done["kinds"].values()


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
    assert done["phase"] == "done" and "drafts" in done["kinds"].values()
    assert gone(log()[0])


def test_report_survives_a_model_that_fails(app, fake):
    exe, model, _ = fake("crash")
    app._engine, app._files["model"] = str(exe), model
    app.start()
    done = finish(app)
    assert done["phase"] == "done" and "matrix" in done["kinds"].values()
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
    assert done["phase"] == "done" and "matrix" in done["kinds"].values()  # the report was already finished


def test_opens_only_its_own_outputs(app, monkeypatch):
    opened = []
    monkeypatch.setattr("mateen.app._open", opened.append)
    app.start()
    finish(app)
    app.open_file("2 - How each outcome was calculated.xlsx")
    app.open_file("../grades.xlsx")
    app.open_file(os.path.abspath("/etc/passwd"))
    assert [p.name for p in opened] == ["2 - How each outcome was calculated.xlsx"]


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
    assert load_workbook(folder / "grades.xlsx")["درجات متين"]["C1"].value == "quiz_1"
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
        assert app.status()["phase"] == "review" and app.status()["linking"] == [0, 14]
        app.cancel()
    status = finish(app)
    assert status["phase"] == "review" and len(app.review()["questions"]) == 14
    app._linker.join(15)  # the page goes on at once, and the model ends a moment later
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

    monkeypatch.setattr("mateen.files.os.replace", locked)
    assert app.change("questions", 2, "marks", "3")["notice"] == "locked"


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows keeps a file from being replaced while a program holds it")
def test_a_file_really_held_by_another_program(reading):
    app, folder = reading
    app.read()
    finish(app)
    path = folder / "course.xlsx"
    before = path.read_bytes()
    with path.open("rb"):
        assert app.change("questions", 2, "marks", "3")["notice"] == "locked"
    assert path.read_bytes() == before
    assert app.change("questions", 2, "marks", "3")["questions"][0]["marks"] == "3"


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
    app._phase, app._outputs, app._used = "done", {"matrix.xlsx": "matrix"}, app._inputs()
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


@pytest.fixture
def suggested(app, fake, monkeypatch):
    """The window after a run with suggestions."""
    monkeypatch.setattr("mateen.engine.LocalModel.ask", lambda self, place, n: {k: "Use more cases." for k in place.schema["properties"]})
    exe, model, log = fake()
    app._engine, app._files["model"] = str(exe), model
    app.start()
    assert "drafts" in finish(app)["kinds"].values()
    return app, log


def report_text(app, files):
    status = app.status()
    path = files.grades.parent / status["folder"] / next(n for n in status["outputs"] if n.endswith(".docx"))
    doc = Document(path)
    return "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])


def test_results_are_on_the_page(app):
    app.start()
    results = finish(app)["results"]
    assert [r["code"] for r in results][:2] == ["1.1", "2.1"]
    assert set(results[0]) == {"code", "text", "target", "actual", "met", "count", "close", "items"} and results[0]["actual"].endswith("%")


def test_an_accepted_suggestion_goes_into_the_report(suggested, files):
    app, log = suggested
    rows = app.suggestions()
    clo = next(r for r in rows if r["place"] == "CLO 1.1")
    assert clo["decision"] == "" and clo["results"] and clo["question"]
    first, asked = report_text(app, files), log()[0]
    assert app.decide(clo["row"], "accept", "=My own wording.", "", "") == ""
    other = next(r for r in rows if r["place"] == "CLO 2.1")
    assert app.decide(other["row"], "reject", "Not this one.", "", "") == ""
    app.finish()
    done = finish(app)
    assert done["phase"] == "done" and not done["problems"], done
    assert done["folder"] == "Mateen output 2"  # the first draft stays as it was
    text = report_text(app, files)
    assert "=My own wording." in text and "Not this one." not in text and "=My own wording." not in first
    assert log()[0] == asked  # the model was not asked again
    assert [r["decision"] for r in app.suggestions() if r["place"] == "CLO 1.1"] == ["accept"]


def test_decisions_that_cannot_be_kept(suggested, files):
    app, _ = suggested
    row = next(r for r in app.suggestions() if r["place"] == "CLO 1.1")["row"]
    plan = next(r for r in app.suggestions() if r["place"] == "Improvement plan")["row"]
    assert app.decide(plan, "accept", " ", "Do it", "None") == "value"  # the name of the outcome alone plans nothing
    assert app.decide(row, "maybe", "Text", "", "") == "value"
    assert app.decide(999, "accept", "Text", "", "") == "value"
    drafts = files.grades.parent / "Mateen output" / "4 - Suggestions to review.xlsx"
    (drafts.parent / f"~${drafts.name}").touch()
    assert app.decide(row, "accept", "Text", "", "") == "locked"
    assert not any(r["decision"] for r in app.suggestions())


def test_a_report_that_cannot_be_finished_leaves_the_first(suggested, files):
    app, _ = suggested
    before = app.status()
    row = next(r for r in app.suggestions() if r["place"] == "CLO 1.1")["row"]
    app.decide(row, "accept", "Text", "", "")
    files.grades.unlink()
    app.finish()
    after = finish(app)
    assert after["problems"] and after["outputs"] == before["outputs"] and after["folder"] == before["folder"]
    assert app.suggestions()


def test_no_suggestions_without_a_model(app):
    assert app.suggestions() is None and app.decide(2, "accept", "Text", "", "") == "value"
    app.start()
    finish(app)
    assert app.suggestions() is None
    assert app.finish()["phase"] == "done"


def test_reviewed_suggestions_are_not_asked_for_again(suggested, files):
    app, log = suggested
    app._files["drafts"] = files.grades.parent / "Mateen output" / "4 - Suggestions to review.xlsx"
    asked = log()[0]
    app.start()
    assert "drafts" not in finish(app)["kinds"].values() and log()[0] == asked


@pytest.fixture
def linking(reading, monkeypatch):
    """The window while the model links: it goes on when the test says so, and gives the golden outcomes."""
    app, folder = reading
    ready, asked, ended = threading.Event(), threading.Event(), threading.Event()

    def slow(questions, clos, ask, done):
        asked.set()
        assert ready.wait(20)
        if ended.is_set():
            raise EngineError("The model was stopped.")
        done(len(questions))
        return [replace(q, outcome="1.1", note=f"This may not be a question of this course. {q.note}".strip()) for q in questions]

    class Local:
        link = None
        stop = lambda self: (ended.set(), ready.set())
        __init__ = begin = lambda self, *a: None
        __enter__ = lambda self: self
        __exit__ = lambda self, *a: None

    monkeypatch.setattr("mateen.app.propose", slow)
    monkeypatch.setattr("mateen.app.LocalModel", Local)
    app._files["model"] = folder / "m.gguf"
    app.read()
    assert asked.wait(20)
    app._thread.join()
    yield app, folder, ready
    ready.set()


def test_the_check_opens_while_the_model_links(linking):
    app, _, ready = linking
    status = app.status()
    assert status["phase"] == "review" and status["linking"] == [0, 14]
    assert app.change("course", 0, "instructor", "Example")["notice"] == ""
    ready.set()
    finish(app)
    assert app.status()["linking"] is None
    seen = app.review()
    assert {q["outcome"] for q in seen["questions"]} == {"1.1"} and not any(q["checked"] for q in seen["questions"])
    assert "Choose the outcome" not in repr(seen) and "may not be" in seen["questions"][0]["note"]
    assert seen["course"]["instructor"]["value"] == "Example"
    assert app.change("course", 0, "semester", "First")["notice"] == ""  # not taken for a change made in Excel


def test_linking_leaves_what_the_instructor_did(linking):
    app, _, ready = linking
    rows = app.review()["questions"]
    app.change("questions", rows[0]["row"], "outcome", "2.1")
    app.change("questions", rows[1]["row"], "text", "Another question")
    app.change("questions", rows[2]["row"], "marks", "7")
    app.remove("questions", rows[3]["row"])
    ready.set()
    finish(app)
    now = app.review()["questions"]
    assert [q["outcome"] for q in now[:4]] == ["2.1", "", "1.1", "1.1"] and now[2]["marks"] == "7" and len(now) == 13


def test_an_outcome_reworded_meanwhile_is_not_filled(linking):
    app, _, ready = linking
    app.change("clos", next(c for c in app.review()["clos"] if c["code"] == "1.1")["row"], "text", "Something else")
    ready.set()
    finish(app)
    assert not any(q["outcome"] for q in app.review()["questions"])


def test_linking_waits_until_excel_is_closed(linking, monkeypatch):
    app, folder, ready = linking
    monkeypatch.setattr("mateen.app.EXCEL_WAIT", 0.05)
    lock = folder / "~$course.xlsx"
    lock.touch()
    ready.set()
    time.sleep(0.3)
    assert app.status()["linking"] and not any(q["outcome"] for q in app.review()["questions"])
    lock.unlink()
    finish(app)
    assert all(q["outcome"] for q in app.review()["questions"])


@pytest.mark.parametrize("how", ["cancel", "read", "_close", "approve"])
def test_linking_ends_when_it_is_no_longer_wanted(linking, monkeypatch, how):
    app, folder, _ = linking
    first = (folder / "course.xlsx").read_bytes()
    monkeypatch.setattr("mateen.app.load_course", lambda path: SimpleNamespace(section="01"))
    monkeypatch.setattr("mateen.app.propose", lambda questions, *a: questions)  # for the second reading
    getattr(app, how)()
    if how != "read":
        assert app.status()["linking"] is None
    finish(app)
    assert (folder / "course.xlsx").read_bytes() == first  # nothing is filled in afterwards


class Answers:
    """A model that ends after a number of answers, as an engine that runs out of memory does."""

    def __init__(self, *limits):
        self.limits, self.made = list(limits), 0

    def __call__(self, *a):
        self.made, limit = self.made + 1, self.limits.pop(0)

        class Local:
            count = 0
            stop = begin = lambda self: None
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None

            def link(self, outcomes, question, schema, seed):
                time.sleep(0.01)  # the tries keep pace, as with a real engine
                with app_lock:
                    Local.count += 1
                    if limit is not None and Local.count > limit:
                        raise EngineError("The model stopped answering (test).")
                return {"outcome": "1.1", "sure": 0.95}

        return Local()


app_lock = threading.Lock()


def test_linking_goes_on_after_the_engine_dies(reading, monkeypatch):
    app, folder = reading
    monkeypatch.setattr("mateen.app.LocalModel", answers := Answers(9, None))
    app._files["model"] = folder / "m.gguf"
    app.read()
    finish(app)
    assert answers.made == 2 and all(q["outcome"] == "1.1" for q in app.review()["questions"])
    assert app.status()["notes"] == []


def test_what_was_linked_stays_when_the_engine_dies_twice(reading, monkeypatch):
    app, folder = reading
    monkeypatch.setattr("mateen.app.LocalModel", Answers(6 + 4 * 5, 6 + 4 * 2))
    app._files["model"] = folder / "m.gguf"
    app.read()
    finish(app)
    seen = app.review()["questions"]
    done = sum(bool(q["outcome"]) for q in seen)
    assert 4 <= done < 14 and sum("stopped before" in q["note"] for q in seen) == 14 - done
    assert app.change("course", 0, "instructor", "Example")["notice"] == ""
    assert "stopped answering" in app.status()["notes"][0]  # still there after an edit


@pytest.fixture
def order(monkeypatch):
    """What happened, in order: the model beginning and ending, and the files read."""
    seen, read = [], read_files

    class Local:
        link = None
        __init__ = lambda self, *a: None
        begin = lambda self: seen.append("begin")
        stop = lambda self: seen.append("stop")
        __enter__ = lambda self: seen.append("enter") or self
        __exit__ = lambda self, *a: seen.append("exit")

    monkeypatch.setattr("mateen.app.LocalModel", Local)
    monkeypatch.setattr("mateen.app.propose", lambda questions, clos, ask, done: list(questions))
    monkeypatch.setattr("mateen.app.read_files", lambda *a: seen.append("read") or read(*a))
    return seen


def test_the_model_loads_while_the_files_are_read(reading, order):
    app, folder = reading
    app._files["model"] = folder / "m.gguf"
    app.read()
    finish(app)
    assert order == ["begin", "read", "enter", "exit"]  # one model, not a second one for the linking


def test_a_model_that_began_ends_when_the_files_cannot_be_read(reading, order, monkeypatch):
    app, folder = reading

    def broken(*a):
        raise InputError(["no"])

    monkeypatch.setattr("mateen.app.read_files", broken)
    app._files["model"] = folder / "m.gguf"
    app.read()
    finish(app)
    assert order == ["begin", "exit"] and app.status()["problems"] == ["no"]


def test_mateen_says_it_can_be_wrong_at_the_start_and_at_the_end():
    script = page()
    first = script.split("files:[", 1)[1].split("],", 1)[0]
    assert "أنا مساعد وممكن أغلط" in first
    assert "أنا مساعد وممكن أغلط" in script.split("const REMIND=", 1)[1].split(";", 1)[0]
    assert script.count(",REMIND]") == 2  # with the results, whether or not the model still writes


# --- Less work for the instructor


def test_all_the_files_at_once_find_their_places(reading, tmp_path):
    app, folder = App(), GOLDEN
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "tiny.gguf").write_bytes(b"GGUF")
    app._ask = lambda kind: [str(folder / "questions.docx"), str(folder / "specification.docx"), str(tmp_path / "tiny.gguf"), str(tmp_path / "notes.txt")]
    status = app.pick("files")
    assert status["files"] == {"specification": "specification.docx", "model": "tiny.gguf", "papers": "questions.docx"}
    assert status["notes"] == ["notes.txt: this is not a Word, Excel or PDF file, so it was left out."]


def test_more_files_are_added_to_the_ones_before():
    app = App()
    app._take([GOLDEN / "questions.docx"])
    app._take([GOLDEN / "specification.docx", GOLDEN / "questions.docx"])
    assert app.status()["files"] == {"specification": "specification.docx", "papers": "questions.docx"}


def test_a_paper_that_cannot_be_read_is_still_a_paper(tmp_path):
    """Reading says what is wrong with it. Here it only must not get lost."""
    (tmp_path / "midterm.pdf").write_bytes(b"broken")
    app = App()
    app._take([tmp_path / "midterm.pdf"])
    assert app.status()["files"] == {"papers": "midterm.pdf"}


def test_a_grade_file_that_is_dropped(app, files):
    app._files.pop("grades")
    app._take([files.grades])
    assert "grades" not in app.status()["files"]  # no course is approved yet
    app.approve()
    app._take([files.grades])
    assert app.status()["files"]["grades"] == files.grades.name


def test_a_checked_course_file_opens_by_itself(reading):
    app, folder = reading
    app.read()
    finish(app)
    other = App()
    other._take([folder / "course.xlsx"])
    assert other.status()["check"] and other.status()["phase"] == "review"


def test_the_model_is_remembered(tmp_path):
    memory, model = tmp_path / "home" / "settings.json", tmp_path / "tiny.gguf"
    model.write_bytes(b"GGUF")
    app = App(memory=memory)
    app._ask = lambda kind: str(model)
    app.pick("model")
    assert App(memory=memory).status()["files"] == {"model": "tiny.gguf"}
    model.unlink()
    assert App(memory=memory).status()["files"] == {}
    memory.write_text("not json")
    assert App(memory=memory).status()["files"] == {}


def test_the_facts_that_repeat_are_offered_from_the_last_course(reading, tmp_path):
    app, folder = reading
    app._memory = tmp_path / "settings.json"
    app.read()
    finish(app)
    assert app.review()["usual"] == {}
    for field in ("instructor", "coordinator", "academic_year", "section", "mastery_threshold"):
        app.change("course", 0, field, str(FILL[field]) if field != "mastery_threshold" else "80%")
    app._remember_course()

    again = App(memory=tmp_path / "settings.json")
    again._ask = app._ask
    again.pick("specification"), again.pick("papers"), again.read()
    finish(again)
    again.change("course", 0, "coordinator", "Someone Else")
    assert again.review()["usual"] == {"instructor": "Example Instructor", "academic_year": "2026-2027", "mastery_threshold": "80%"}  # not the section
    course = again.usual()["course"]
    assert (course["instructor"]["value"], course["coordinator"]["value"], course["mastery_threshold"]["value"]) == ("Example Instructor", "Someone Else", "80%")
    assert course["section"]["value"] == "" and again.review()["usual"] == {}


def test_a_new_course_begins_empty_but_keeps_the_model(reading, tmp_path):
    app, folder = reading
    app._files["model"] = tmp_path / "tiny.gguf"
    app.read()
    finish(app)
    status = app.restart()
    assert status["files"] == {"model": "tiny.gguf"} and status["phase"] == "files" and not status["check"] and not status["approved"]
    assert (folder / "course.xlsx").exists()


def test_the_page_cannot_reach_other_computers():
    from mateen.app import _offline

    arguments = _offline("--disable-features=ElasticOverscroll --allow-file-access-from-files")
    assert '--host-resolver-rules="MAP * ~NOTFOUND"' in arguments and "--allow-file-access-from-files" in arguments
    assert arguments.count("--disable-features=") == 1  # of two, only the last would count
    assert "--disable-features=ElasticOverscroll,msOneAuthWAM" in arguments


def test_who_mateen_is_needs_no_model(app):
    assert "متين" in app.talk("وش اسمك؟") and SITE in app.talk("من برمجك؟")


def test_talking_without_a_model_says_what_is_missing(app):
    app._files.pop("model", None)
    assert app.talk("وش المخرج؟") == NO_MODEL["ar"]


def test_talking_starts_the_model_and_keeps_it(app, fake):
    exe, model, log = fake()
    app._engine, app._files["model"] = str(exe), model
    app.talk("وش المخرج؟")
    first = log()[0]
    app.talk("وش المستهدف؟")
    assert log()[0] == first and not gone(first)
    app._close()
    assert gone(first)


def test_the_model_of_the_conversation_ends_when_it_is_quiet(app, fake, monkeypatch):
    monkeypatch.setattr("mateen.app.QUIET", 0.1)
    exe, model, log = fake()
    app._engine, app._files["model"] = str(exe), model
    app.talk("وش المخرج؟")
    end = time.monotonic() + 10
    while not gone(log()[0]):
        assert time.monotonic() < end
        time.sleep(0.02)


def test_work_ends_the_conversation(app, fake):
    exe, model, log = fake()
    app._engine, app._files["model"] = str(exe), model
    app.talk("وش المخرج؟")
    talking = log()[0]
    del app._files["model"]
    app.start()
    assert gone(talking)
    assert finish(app)["phase"] == "done"


def test_no_model_for_talk_while_mateen_works(app, fake):
    _, model, _ = fake()
    app._files["model"] = model
    app._phase = "working"
    assert app.talk("وش المخرج؟") == BUSY["ar"] and "متين" in app.talk("من أنت؟")
    app._phase, app._linking = "review", {"progress": [0, 1]}
    assert app.talk("وش المخرج؟") == BUSY["ar"]
    app._linking = None


def test_a_model_that_cannot_talk(app, fake):
    exe, model, _ = fake("crash")
    app._engine, app._files["model"] = str(exe), model
    assert app.talk("وش المخرج؟") == TROUBLE["ar"]


def test_what_the_conversation_knows(app, fake, monkeypatch):
    app.start()
    finish(app)
    exe, model, _ = fake()
    app._engine, app._files["model"] = str(exe), model
    given = []
    monkeypatch.setattr("mateen.chat.talk", lambda text, results, model, turn: given.append(results) or "")
    app.talk("وش النتائج؟")
    assert [set(r) for r in given[0]] == [{"code", "text", "target", "actual", "met", "count", "close", "items"}] * 2  # nothing about a student


def test_no_name_is_given_to_two_things():
    """Once the conversation kept its last ideas where the report of the last semester waits, and each spoiled the other."""
    begun = next(f for f in ast.walk(ast.parse(Path(mateen.app.__file__).read_text(encoding="utf-8"))) if isinstance(f, ast.FunctionDef) and f.name == "__init__")
    typed = [s.target.attr for s in begun.body if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Attribute)]
    plain = [x.attr for s in begun.body if isinstance(s, ast.Assign) for t in s.targets for x in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name)]
    assert len(typed + plain) > 40 and sorted(typed + plain) == sorted({*typed, *plain})


def test_others_are_for_the_last_ideas_also_after_another_question(app, fake, monkeypatch):
    exe, model, _ = fake()
    app._engine, app._files["model"] = str(exe), model
    given = []
    monkeypatch.setattr("mateen.chat.talk", lambda text, results, model, turn: given.append((text, turn)) or (chat.CHOICE_IS_YOURS["ar"] if "أفكار" in text else "x"))
    for text in ("عطني غيرها", "أفكار للمخرج 2.1", "وش النتائج؟", "عطني غيرها"):
        app.talk(text)
    assert given == [("عطني غيرها", 0), ("أفكار للمخرج 2.1", 0), ("وش النتائج؟", 1), ("أفكار للمخرج 2.1", 1)]


def test_the_only_site_it_opens(app, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    app.site()
    assert opened == [SITE]


def test_the_window_names_its_developer(monkeypatch):
    opened = []
    monkeypatch.setattr("mateen.app.webbrowser.open", opened.append)
    assert "تم تطويره من قبل عناد الروقي" in page()
    App().site()
    assert opened == ["https://enadalruqi.sa"]
