"""The last offering: its plan and results are read from its report, and compared with this one. All data are invented."""

# ruff: noqa: F811

import json
from fractions import Fraction

import pytest
from conftest import GOLDEN_ROWS
from docx import Document
from openpyxl import load_workbook
from test_bubbles import folder, pictures  # noqa: F401
from test_check import fill, make
from test_transfer import app  # noqa: F401

from mateen import review
from mateen import chat
from mateen.assessment import compare, evaluate
from mateen.inputs import load_course, load_grades
from mateen.last import read_last
from mateen.model import InputError, Row
from mateen.report import PLAN, write_report

PLANS = (Row(PLAN, "CLO 2.1: Use more worked examples", "Add one each week", "None"), Row(PLAN, "Renew the laboratory guide.", "Write it in summer", "Two assistants"))
LAST = """
[[last_results]]
code = "1.1"
text = "Explain core structures"
target = 0.75
actual = 0.5
threshold = 0.8

[[last_results]]
code = "2.1"
text = "Choose a structure"
target = 0.75
actual = 0.6
threshold = 0.8
"""


@pytest.fixture
def report(files, tmp_path):
    """The report of an earlier semester, as the instructor would have it."""

    def _report(change=lambda text: text, plans=PLANS, edit=lambda doc: None):
        files.write_grades(GOLDEN_ROWS)
        before = files.course.read_text()
        files.write_course(change(before.replace("2026-2027", "2025-2026")))
        course = load_course(files.course)
        path = tmp_path / "last report.docx"
        write_report(path, course, evaluate(course, load_grades(files.grades, course)[0]), plans)
        files.write_course(before)
        doc = Document(path)
        edit(doc)
        doc.save(path)
        return path

    return _report


def compared(files, more=LAST):
    files.write_grades(GOLDEN_ROWS)
    files.write_course(files.course.read_text() + more)
    course = load_course(files.course)
    return course, evaluate(course, load_grades(files.grades, course)[0])


def table(doc, first):
    return next(rows for t in doc.tables if (rows := [[c.text for c in r.cells] for r in t.rows])[0][0] == first)


def test_a_report_gives_its_plan_and_its_results(report, files):
    last = read_last(report())
    assert (last.code, last.title, last.year, last.semester) == ("DS2221", "Data Structures", "2025-2026", "First")
    assert last.plan == ("CLO 2.1: Use more worked examples. Add one each week", "Renew the laboratory guide. Write it in summer")
    now = evaluate(load_course(files.course), load_grades(files.grades, load_course(files.course))[0])
    assert [(r.code, r.text, r.target, r.threshold) for r in last.results] == [
        ("1.1", "Explain core structures", Fraction(3, 4), Fraction(4, 5)), ("2.1", "Choose a structure", Fraction(3, 4), Fraction(4, 5))]  # fmt: skip
    assert [r.actual for r in last.results] == [Fraction(int(c.actual * 1000 + Fraction(1, 2)), 1000) for c in now.clos]


def test_what_was_never_filled_in_is_not_a_plan(report):
    assert read_last(report(plans=())).plan == ()


def test_the_standard_of_an_outcome_is_not_its_text(report):
    path = report(lambda t: t.replace('text = "Choose a structure"', 'text = "Choose a structure"\nstandard = "ABET 2"'))
    assert read_last(path).results[1].text == "Choose a structure"


def test_an_outcome_without_figures_stays_without(report):
    path = report(lambda t: t.replace("target = 0.75", "", 1))
    assert read_last(path).results[0].target is None


def test_another_word_file_is_refused(tmp_path):
    doc = Document()
    doc.add_table(2, 2).cell(0, 0).text = "Course Title"
    doc.save(tmp_path / "x.docx")
    with pytest.raises(InputError):
        read_last(tmp_path / "x.docx")


def test_the_change_is_the_difference_of_the_figures_shown(files):
    rows = compare(*compared(files))
    assert [r.code for r in rows] == ["1.1", "2.1"]
    for r in rows:
        assert r.points == r.now - r.before and r.why == ""
        assert r.again == (r.now < Fraction(3, 4))


@pytest.mark.parametrize(("old", "new", "why"), [
    ('text = "Explain core structures"', 'text = "Draw core structures"', "text"),
    ("threshold = 0.8", "threshold = 0.6", "threshold"),
    ('code = "1.1"', 'code = "9.9"', "new"),
    ("actual = 0.5\n", "", "unmeasured"),
])  # fmt: skip
def test_what_cannot_be_compared_is_not(files, old, new, why):
    first = compare(*compared(files, LAST.replace(old, new, 1)))[0]
    assert first.why == why and first.points is None and not first.again


def test_an_unknown_threshold_is_not_taken_for_the_same(files):
    assert compare(*compared(files, LAST.replace("threshold = 0.8\n", "")))[0].why == "threshold"


def test_the_report_shows_the_comparison(files, tmp_path):
    course, results = compared(files)
    write_report(tmp_path / "r.docx", course, results)
    doc = Document(tmp_path / "r.docx")
    head, first, second = table(doc, "CLO")
    assert head == ["CLO", "Last Offering", "This Offering", "Change"]
    assert first[:2] == ["1.1", "50.0%"] and first[3].endswith(" points") and second[1] == "60.0%"
    assert any("does not show by itself" in p.text for p in doc.paragraphs)
    assert read_last(tmp_path / "r.docx").results[0].text == "Explain core structures"  # its own table is still found


def test_a_report_without_an_earlier_one_has_no_comparison(files, tmp_path):
    write_report(tmp_path / "r.docx", *compared(files, ""))
    assert not any(t.rows[0].cells[0].text == "CLO" for t in Document(tmp_path / "r.docx").tables)


# --- In the course file


def test_the_course_file_keeps_it(tmp_path, report):
    path = tmp_path / "course.xlsx"
    make(path)
    fill(path)  # it says that this is the first offering
    last = read_last(report())
    assert review.put_last(path, last) == 2
    seen = review.view(path)
    assert [a["action"] for a in seen["actions"]] == list(last.plan) and all(a["achieved"] == "" for a in seen["actions"])
    assert seen["course"]["first_offering"]["value"] == "" and len(seen["last"]) == 2
    with pytest.raises(InputError):  # how much was done is for the instructor to say
        load_course(path)
    for a in seen["actions"]:
        review.change(path, "actions", a["row"], "achieved", "80%")
    assert load_course(path).report.last_results == last.results
    assert review.put_last(path, last) == 0  # and what was typed stays
    assert [a["achieved"] for a in review.view(path)["actions"]] == ["80%", "80%"]
    review.put_last(path, None)
    assert load_course(path).report.last_results == () and len(review.view(path)["actions"]) == 2


def test_a_formula_in_a_plan_is_only_text(tmp_path, report):
    path = tmp_path / "course.xlsx"
    make(path)
    review.put_last(path, read_last(report(plans=(Row(PLAN, "=1+1", "Do it", "None"),))))
    assert load_workbook(path)["Last offering"]["A2"].data_type == "s"


def test_a_bad_figure_in_the_sheet_names_its_cell(tmp_path, report):
    path = tmp_path / "course.xlsx"
    make(path)
    fill(path)
    review.put_last(path, read_last(report(plans=())))
    wb = load_workbook(path)
    wb["Last results"]["D2"] = "many"
    wb.save(path)
    with pytest.raises(InputError, match="Last results!D2"):
        load_course(path)


# --- From the page


def choose(app, path):
    app._ask = lambda kind: str(path) if kind == "last" else None


def same_course(app):
    course = app.review()["course"]
    return lambda t: t.replace("DS2221", course["code"]["value"])


def test_the_page_takes_the_report(app, report):
    choose(app, report(same_course(app)))
    assert app.last_take() == {"why": "", "actions": 2, "outcomes": 2}
    assert len(app.review()["last"]) == 2
    assert app.last_drop() == "" and not app.review()["last"]


def test_a_report_of_another_course_is_asked_about(app, report):
    choose(app, report())
    told = app.last_take()
    assert told["why"] == "other" and "DS2221" in told["course"] and not app.review()["last"]
    assert app.last_take(True)["why"] == "" and len(app.review()["last"]) == 2


def test_the_conversation_leaves_the_waiting_report_alone(app, report, fake, monkeypatch):
    exe, model, _ = fake()
    app._engine, app._files["model"] = str(exe), model
    monkeypatch.setattr("mateen.chat.talk", lambda *_: chat.CHOICE_IS_YOURS["ar"])
    choose(app, report())
    assert app.last_take()["why"] == "other"
    for text in ("عطني غيرها", "أفكار للمخرج 2.1", "عطني غيرها"):
        app.talk(text)
    assert app.last_take(True)["why"] == "" and len(app.review()["last"]) == 2


def test_the_report_of_this_semester_is_not_the_last_one(app, report):
    course = app.review()["course"]
    path = report(lambda t: same_course(app)(t).replace("2025-2026", course["academic_year"]["value"]).replace('"First"', f'"{course["semester"]["value"]}"'))
    choose(app, path)
    assert app.last_take() == {"why": "same"} and not app.review()["last"]


def test_what_the_page_cannot_do(app, tmp_path):
    choose(app, None)
    app._ask = lambda kind: None
    assert app.last_take() == {"why": "cancelled"} and app.last_take(True) == {"why": "cancelled"}
    (tmp_path / "bad.docx").write_text("x")
    choose(app, tmp_path / "bad.docx")
    assert app.last_take() == {"why": "file"} and str(tmp_path) not in json.dumps(app.status())


def test_the_results_on_the_page_and_in_the_audit(files, tmp_path):
    from mateen import cli
    from mateen.app import App

    compared(files)
    assert cli.main(["build", str(files.course), str(files.grades), "--out", str(tmp_path / "out")]) == 0
    audit = json.loads((tmp_path / "out" / "audit.json").read_text(encoding="utf-8"))
    assert audit["last_offering"][0] == {"code": "1.1", "actual": 0.5, "target": 0.75, "mastery_threshold": 0.8}
    app = App(engine="absent-engine", memory=tmp_path / "home" / "settings.json")
    app._files |= {"course": files.course, "grades": files.grades}
    app._work(dict(app._files))
    first = app.status()["results"][0]["last"]
    assert first["before"] == "50.0%" and first["why"] == "" and isinstance(first["again"], bool)
    app._close()

