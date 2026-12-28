"""From the exam Mateen wrote to the course file, and from the bubble sheets to the grade file. All students are invented."""

import json
import os
from fractions import Fraction
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook
from test_bubbles import KEY, folder, pictures, take  # noqa: F401
from test_check import fill, make

import mateen.app as mateen_app
import mateen.questions as q
from mateen.app import App
from mateen.inputs import load_course
from mateen.writer import Written

MIDTERM = "Midterm exam"


def written(n: int, right: int) -> Written:
    options = [f"option {n}{x}" for x in "abcd"]
    return Written("choice", f"Question number {n}?", options[right], options, source=f"Fact {n}.")


def fill_exam(app, **outcomes) -> None:
    """As many choices as the bubble sheets of these tests have, and one essay. The key is theirs."""
    exam = app._exam
    exam.items = [q._item(n, written(n, 0)) for n in range(1, len(KEY) + 1)]
    for item, right in zip(sorted(exam.items, key=q._order), KEY, strict=True):
        item.right = right
    exam.items.append(q._item(99, Written("essay", "Explain power.", "", points=["One", "Two"], source="Fact.")))
    exam._next = 100
    for item in exam.items:
        assert exam.approve(item.id, item.question, item.options, item.right, item.answer, item.points, "2" if item.id == 99 else "1", outcomes.get("outcome", "")) == ""


@pytest.fixture
def app(folder):  # noqa: F811
    app = App(engine="absent-engine", memory=folder / "home" / "settings.json")
    make(folder / "course.xlsx")
    fill(folder / "course.xlsx")
    app._open_course(folder / "course.xlsx")
    app.review()
    app._ask = lambda kind: str(folder)
    yield app
    app._close()


def questions(app, name=MIDTERM):
    return [x for x in app.review()["questions"] if x["assessment"] == name]


# --- Which outcomes the exam measures


def test_the_exam_says_what_it_gives_each_outcome(app):
    fill_exam(app, outcome="1.1")
    essay = next(i for i in app._exam.items if i.kind == "essay")
    app._exam.approve(essay.id, essay.question, [], None, "", essay.points, "2.5", "1.2")
    first = app._exam.items[0]
    app._exam.approve(first.id, first.question, first.options, first.right, "", [], "1", "")
    assert app.status()["exam"]["outcomes"] == {"": [1, "1"], "1.1": [len(KEY) - 1, str(len(KEY) - 1)], "1.2": [1, "2.5"]}
    app.exam_reopen(essay.id)  # not in the exam until it is approved again
    assert "1.2" not in app.status()["exam"]["outcomes"]


def test_the_course_says_which_assessments_measure_an_outcome(app):
    rows = app.review()["questions"]
    for o in app.status()["outline"]["outcomes"]:
        assert o["in"] == list(dict.fromkeys(q["assessment"] for q in rows if q["outcome"] == o["code"]))
    assert any(o["in"] for o in app.status()["outline"]["outcomes"])


# --- Kept when Mateen closes


def test_the_questions_are_there_after_mateen_was_closed(app, folder):  # noqa: F811
    fill_exam(app, outcome="1.1")
    app._exam.reopen(3)
    assert app.exam_save(9) == ""
    before = app.status()["exam"]
    again = App(engine="absent-engine", memory=folder / "home" / "settings.json")
    after = again.status()["exam"]
    assert after["restored"] and not before["restored"]
    assert {k: v for k, v in after.items() if k != "restored"} == {k: v for k, v in before.items() if k != "restored"}
    assert again._exam.answers() == app._exam.answers()
    if os.name != "nt":
        assert (folder / "home" / "exam.json").stat().st_mode & 0o777 == 0o600
    again.exam_clear()
    assert not (folder / "home" / "exam.json").exists()
    assert App(memory=folder / "home" / "settings.json").status()["exam"]["items"] == []


def test_a_damaged_copy_does_not_stop_mateen_and_is_not_thrown_away(tmp_path):
    (tmp_path / "exam.json").write_text('{"items": [{"id": 1}]}')
    app = App(memory=tmp_path / "settings.json")
    assert app.status()["exam"]["items"] == [] and not app.status()["exam"]["restored"]
    assert (tmp_path / "exam-damaged.json").exists()


def test_a_copy_that_cannot_be_kept_is_told(app, monkeypatch):
    monkeypatch.setattr(q, "save_own", lambda *a: (_ for _ in ()).throw(OSError("full")))
    fill_exam(app)
    assert app.status()["exam"]["unkept"]


def test_nothing_is_kept_without_a_place(tmp_path):
    app = App()
    fill_exam(app)
    assert not app.status()["exam"]["unkept"]


# --- Into the course file


def test_the_page_knows_the_outcomes_and_assessments_of_the_course(app, folder):  # noqa: F811
    course = app.status()["outline"]
    assert course["outcomes"][0]["code"] == "1.1" and course["outcomes"][0]["text"]
    assert {a["name"]: a["questions"] for a in course["assessments"]}[MIDTERM] == len(questions(app))
    facts = app.review()["course"]
    assert [course[k] for k in ("title", "section", "threshold")] == [facts[f]["value"] for f in ("title", "section", "mastery_threshold")] and course["title"]
    assert App().status()["outline"] is None


def test_the_exam_takes_the_place_of_the_questions_of_its_assessment(app, folder):  # noqa: F811
    others = [x["item"] for x in app.review()["questions"] if x["assessment"] != MIDTERM]
    assert app.exam_to_course(MIDTERM) == "unsaved"
    fill_exam(app, outcome="1.1")
    assert app.exam_to_course(MIDTERM) == "unsaved"
    assert app.exam_save(0) == ""
    assert app.exam_to_course("Oral") == "value"
    assert app.exam_to_course(MIDTERM) == ""
    rows = questions(app)
    assert [r["source"] for r in rows] == [f"Mateen exam, question {n}" for n in range(1, len(KEY) + 2)]
    assert [r["marks"] for r in rows] == ["1"] * len(KEY) + ["2"] and {r["outcome"] for r in rows} == {"1.1"}
    assert not any(r["checked"] for r in rows) and len({r["item"] for r in rows}) == len(rows)
    assert rows[0]["text"].startswith("Question number") and "option" in rows[0]["text"] and rows[-1]["text"] == "Explain power."
    assert [x["item"] for x in app.review()["questions"] if x["assessment"] != MIDTERM] == others
    assert [a["name"] for a in app.status()["outline"]["assessments"] if a["mateen"]] == [MIDTERM]
    assert app.exam_to_course(MIDTERM) == "" and len(questions(app)) == len(rows)  # not twice
    app.confirm([r["row"] for r in questions(app)])
    assert app.approve()["approved"] and sum(i.max for i in load_course(folder / "course.xlsx").items if i.id.startswith("midterm")) == len(KEY) + 2


def test_a_question_changed_after_the_paper_was_made_is_not_put_in(app):
    fill_exam(app, outcome="1.1")
    app.exam_save(0)
    i = app._exam.items[0]
    assert app.exam_approve(i.id, i.question, i.options, i.right, "", [], "3", "1.1") == ""
    assert app.status()["exam"]["stale"] and app.exam_to_course(MIDTERM) == "stale"
    app.exam_save(0)
    assert not app.status()["exam"]["stale"] and app.exam_to_course(MIDTERM) == ""
    assert app.exam_approve(i.id, i.question, i.options, i.right, "", [], "3", "2.1") == ""
    assert not app.status()["exam"]["stale"]  # the outcome is not on the paper


def test_an_outcome_of_another_course_is_left_open(app):
    fill_exam(app, outcome="9.9")
    app.exam_save(0)
    assert app.exam_to_course(MIDTERM) == ""
    assert {(r["outcome"], r["note"]) for r in questions(app)} == {("", "Choose the outcome.")}


def test_the_model_proposes_the_outcomes_that_were_left_open(app, folder, monkeypatch):  # noqa: F811
    class Local:
        def __init__(self, *about): ...
        def __enter__(self): return self
        def __exit__(self, *error): ...
        def stop(self): ...
        link = None

    monkeypatch.setattr(mateen_app, "LocalModel", Local)
    asked = []

    def propose(some, clos, ask, done):
        from dataclasses import replace

        asked.extend(x.text for x in some)
        return [replace(x, outcome=clos[1].code) for x in some]

    monkeypatch.setattr(mateen_app, "propose", propose)
    fill_exam(app)
    app._exam.items[0].outcome = "1.1"
    app.exam_save(0)
    app._files["model"] = folder / "m.gguf"
    assert app.exam_to_course(MIDTERM) == ""
    app._linker.join(10)
    rows = questions(app)
    assert len(asked) == len(KEY) and sorted(r["outcome"] for r in rows) == ["1.1"] + ["1.2"] * len(KEY)
    assert not any(r["checked"] for r in rows)


def test_the_course_file_is_left_alone_while_excel_has_it(app, folder):  # noqa: F811
    fill_exam(app, outcome="1.1")
    app.exam_save(0)
    before = (folder / "course.xlsx").read_bytes()
    (folder / "~$course.xlsx").write_text("")
    assert app.exam_to_course(MIDTERM) == "locked" and (folder / "course.xlsx").read_bytes() == before
    app.restart()
    assert app.exam_to_course(MIDTERM) == "course"


# --- The key and the marks of the bubble sheets


def test_the_sheets_take_the_key_and_marks_of_the_exam(app, folder):  # noqa: F811
    fill_exam(app)
    first = sorted(app._exam.items, key=q._order)[0]
    app.exam_approve(first.id, first.question, first.options, first.right, "", [], "2.5", "")
    assert app.sheets_from_exam() == "value"
    assert app.exam_save(9) == ""
    take(app, folder, "a", "b")
    assert app.status()["sheets"]["offer"] and app.status()["sheets"]["key"] == [None] * len(KEY)
    app.exam_drop(first.id)  # the students had the paper as it was
    assert app.sheets_from_exam() == ""
    s = app.status()["sheets"]
    assert s["key"] == list(KEY) and s["marks"] == ["2.5"] + ["1"] * (len(KEY) - 1) and not s["offer"]


def test_a_sheet_of_another_form_is_not_offered_the_key(app, folder):  # noqa: F811
    fill_exam(app)
    app._exam.reopen(1)
    app.exam_save(9)
    take(app, folder, "a")
    assert not app.status()["sheets"]["offer"] and app.sheets_from_exam() == "value"


# --- Marks into the grade file


@pytest.fixture
def marked(app, folder):  # noqa: F811
    """The whole way: exam, course file, grade file from the class list, sheets a and b approved."""
    fill_exam(app, outcome="1.1")
    app.exam_save(9)
    app.exam_to_course(MIDTERM)
    app.confirm([r["row"] for r in questions(app)])
    app.approve()
    book = Workbook()
    for row in (("Name", "Student ID"), ("x", 441234567), ("y", "441234568"), ("z", 441234569)):
        book.active.append(row)
    book.save(folder / "class.xlsx")
    app._files["students"] = folder / "class.xlsx"
    app.template()
    take(app, folder, "a", "b")
    app.sheets_from_exam()
    for p in app.status()["sheets"]["papers"]:
        assert app.sheets_approve(p["id"], p["number"], app.sheets_paper(p["id"])["answers"]) == ""
    return app


def grades(app) -> dict:
    ws = load_workbook(app._files["grades"])["درجات متين"]
    heads = [c.value for c in ws[1]]
    return {str(r[heads.index("الرقم الجامعي")].value): {h: c.value for h, c in zip(heads, r, strict=True)} for r in ws.iter_rows(min_row=2)}


def test_marks_are_shown_first_and_then_written(marked):
    before = marked._files["grades"].read_bytes()
    assert marked.sheets_grades_save(MIDTERM)["why"] == "changed"  # nothing was shown yet
    marked._shown = None
    seen = marked.sheets_grades(MIDTERM)
    assert (seen["why"], seen["students"], seen["missing"], seen["without"], seen["changed"]) == ("", 2, [], 1, [])
    assert [i["n"] for i in seen["items"]] == list(range(1, len(KEY) + 1)) and seen["items"][0]["text"].startswith("Question number")
    assert marked._files["grades"].read_bytes() == before
    assert marked.sheets_grades_save(MIDTERM)["why"] == ""
    names, rows = [i["item"] for i in seen["items"]], grades(marked)
    assert [rows["441234567"][n] for n in names] == [1] * len(KEY)
    assert [rows["441234568"][n] for n in names] == [0] + [1] * (len(KEY) - 1)
    assert all(rows["441234569"][n] is None for n in names)
    essay = questions(marked)[-1]["item"]
    assert rows["441234567"][essay] is None and rows["441234567"]["الاسم"] == "x"


def test_a_mark_that_would_change_is_shown(marked):
    seen = marked.sheets_grades(MIDTERM)
    marked.sheets_grades_save(MIDTERM)
    assert marked.sheets_grades(MIDTERM)["changed"] == [] and marked.sheets_grades(MIDTERM)["same"]
    path = marked._files["grades"]
    book = load_workbook(path)
    ws = book["درجات متين"]
    at = [c.value for c in ws[1]].index(seen["items"][1]["item"])
    ws[2][at].value = "absent"
    book.save(path)
    assert marked.sheets_grades_save(MIDTERM)["why"] == "changed" and load_workbook(path)["درجات متين"][2][at].value == "absent"
    now = marked.sheets_grades(MIDTERM)
    assert now["changed"] == [{"number": "441234567", "n": 2, "old": "absent", "new": "1"}] and not now["same"]
    assert marked.sheets_grades_save(MIDTERM)["why"] == "" and load_workbook(path)["درجات متين"][2][at].value == 1


def test_only_known_active_students_get_marks(marked):
    path = marked._files["grades"]
    book = load_workbook(path)
    ws = book["درجات متين"]
    heads = [c.value for c in ws[1]]
    ws[2][heads.index("الرقم الجامعي")].value = "441000001"
    ws[3][heads.index("الحالة")].value = "withdrawn"
    book.save(path)
    seen = marked.sheets_grades(MIDTERM)
    assert (seen["students"], seen["missing"], seen["inactive"], seen["without"]) == (0, ["441234567"], ["441234568"], 2)
    assert marked.sheets_grades_save(MIDTERM)["why"] == "nobody"
    ws[2][heads.index("الرقم الجامعي")].value = ws[4][heads.index("الرقم الجامعي")].value = "441234567"
    book.save(path)
    assert marked.sheets_grades(MIDTERM)["missing"] == ["441234567"]  # two rows with one number: nobody knows whose


def test_marks_need_the_same_questions_in_both_places(marked):
    assert marked.sheets_mark("3", 2) == ""
    assert marked.sheets_grades(MIDTERM) == {"why": "marks", "questions": [2]}
    marked.sheets_mark("1", 2)
    other = next(a["name"] for a in marked.status()["outline"]["assessments"] if a["name"] != MIDTERM)
    assert marked.sheets_grades(other)["why"] == "count"
    row = questions(marked)[0]["row"]
    marked.add("questions", row)
    assert marked.sheets_grades(MIDTERM)["why"] == "course"  # not approved any more


def test_a_paper_mateen_did_not_write_goes_by_order(marked, folder):  # noqa: F811
    book = load_workbook(folder / "course.xlsx")
    for r in book["Questions"].iter_rows(min_row=2):
        if str(r[8].value).startswith("Mateen exam"):
            r[8].value = "paper.docx" if r[4].value and r[2].value == 1 else None
            if r[2].value == 2:
                r[1].value = next(a.value for a in book["Assessments"]["A"][1:] if a.value != MIDTERM)
    book.save(folder / "course.xlsx")
    marked.review()
    marked.approve()
    assert marked.sheets_grades(MIDTERM)["why"] == ""


def test_what_is_missing_is_said(app, marked, folder):  # noqa: F811
    path = marked._files.pop("grades")
    assert marked.sheets_grades(MIDTERM)["why"] == "grades"
    marked._files["grades"] = path
    marked.sheets_grades(MIDTERM)
    (path.parent / f"~${path.name}").write_text("")
    assert marked.sheets_grades_save(MIDTERM)["why"] == "locked"
    book = load_workbook(path)
    ws = book["درجات متين"]
    ws.delete_cols([c.value for c in ws[1]].index("الرقم الجامعي") + 1)
    book.save(path)
    assert marked.sheets_grades(MIDTERM)["why"] == "ids"
    ws["A1"].value = "x"
    book.save(path)
    seen = marked.sheets_grades(MIDTERM)
    assert seen["why"] == "file" and seen["problems"] and "4412" not in json.dumps(seen)
    marked.sheets_clear()
    assert marked.sheets_grades(MIDTERM)["why"] == "sheets"


# --- Choosing files


def test_several_lectures_can_be_chosen_at_once():
    asked = []

    def dialog(kind, **how):
        asked.append(how)
        return ("/x/a.pptx", "/x/b.pptx")

    window = SimpleNamespace(create_file_dialog=dialog)
    assert mateen_app._choose(window, "lectures") == ["/x/a.pptx", "/x/b.pptx"] and asked[0]["allow_multiple"]
    assert mateen_app._choose(window, "class") == "/x/a.pptx" and not asked[1]["allow_multiple"]


def test_half_marks_stay_exact(app):
    fill_exam(app, outcome="1.1")
    item = app._exam.items[0]
    app.exam_approve(item.id, item.question, item.options, item.right, "", [], "0.75", "1.1")
    app.exam_save(0)
    app.exam_to_course(MIDTERM)
    assert sum(Fraction(r["marks"]) for r in questions(app)) == len(KEY) + 1 + Fraction(3, 4)
