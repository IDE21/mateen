"""The topics of the course: read from the specification, marked by the instructor, and told in the report. All data are invented."""

# ruff: noqa: F811

import pytest
from conftest import GOLDEN_ROWS
from docx import Document
from forms import make_form
from openpyxl import load_workbook
from test_check import fill, make, values
from test_office import book

from mateen import review
from mateen.app import App
from mateen.assessment import evaluate
from mateen.form import fill_form
from mateen.inputs import load_course, load_grades
from mateen.intake import Specification, read_specification
from mateen.check import write_check
from mateen.model import InputError, Topic
from mateen.report import TODO, write_report

HEADS = {"en": ("No", "List of Topics", "Contact Hours"), "ar": ("م", "قائمة الموضوعات", "الساعات التدريسية المتوقعة")}


def spec_with(path, rows, heads=HEADS["en"]):
    doc = Document()
    contents = doc.add_table(2, 2)  # the list of contents of the form itself
    contents.cell(0, 0).text, contents.cell(0, 1).text = "Content", "Page"
    t = doc.add_table(0, 3)
    for row in (heads, *rows):
        for cell, text in zip(t.add_row().cells, row, strict=True):
            cell.text = text
    doc.save(path)
    return read_specification(path).topics


def test_topics_are_read_without_their_details_and_the_total(tmp_path):
    found = spec_with(tmp_path / "s.docx", [("1.", "Stacks and\nqueues\nPush and pop", "4"), ("", "Trees\nBinary trees", "6"), ("", "", ""), ("2", "Total", ""), ("Total", "Total", "10")])
    assert [t.text for t in found] == ["Stacks and queues", "Trees"]
    assert found[1].source == "s.docx, table 2, row 3"


def test_arabic_topics(tmp_path):
    found = spec_with(tmp_path / "s.docx", [("1", "المكدسات", "4"), ("2", "الأشجار", "6"), ("المجموع", "المجموع", "10")], HEADS["ar"])
    assert [t.text for t in found] == ["المكدسات", "الأشجار"]


def test_topics_in_excel_right_under_another_table(tmp_path):
    book(tmp_path / "s.xlsx", Spec=[["Assessment activity", "Percentage"], ["Midterm", 40], ["Final", 60], list(HEADS["en"]), [1, "Stacks", 4], [2, "Trees", 6]])
    found = read_specification(tmp_path / "s.xlsx")
    assert [t.text for t in found.topics] == ["Stacks", "Trees"] and [a.name for a in found.assessments] == ["Midterm", "Final"]


# --- The course file


@pytest.fixture
def course(tmp_path):
    path = tmp_path / "course.xlsx"
    make(path)
    fill(path)
    wb = load_workbook(path)
    ws = wb["Topics"]
    ws.delete_rows(2, 50)
    for n, name in enumerate(("Stacks", "Trees", "Graphs"), 2):
        ws.cell(n, 1).value = name
    wb.save(path)
    return path


def test_the_check_file_lists_what_was_read(tmp_path):
    topics = spec_with(tmp_path / "s.docx", [("1", "Stacks", "4")])
    write_check(tmp_path / "c.xlsx", Specification({}, [], [], topics), [], None)
    assert values(tmp_path / "c.xlsx", "Topics") == [("Stacks", None, None, None, None, "s.docx, table 2, row 2")]


def test_a_topic_is_covered_or_not_or_nobody_said(course):
    review.change(course, "topics", 2, "covered", "yes")
    review.change(course, "topics", 3, "covered", "no")
    review.change(course, "topics", 3, "reason", "Two lectures fell on holidays")
    assert load_course(course).report.topics == (Topic("Stacks", True), Topic("Trees", False, "Two lectures fell on holidays"), Topic("Graphs"))
    with pytest.raises(review.Refused):
        review.change(course, "topics", 2, "covered", "maybe")


def test_the_rest_was_covered(course):
    review.change(course, "topics", 3, "covered", "no")
    review.cover_rest(course)
    assert [t.covered for t in load_course(course).report.topics] == [True, False, True]


def test_all_was_covered_when_no_list_was_read(course):
    for _ in range(3):
        review.remove(course, "topics", 2)
    review.cover_rest(course)
    assert [t.covered for t in load_course(course).report.topics] == [True]


def test_an_added_topic_is_one_that_was_not_covered(course):
    review.add(course, "topics")
    assert review.view(course)["topics"][-1] | {"row": 0} == {"row": 0, "topic": "New topic", "covered": "no", "reason": "", "impact": "", "instead": "", "source": ""}


def test_a_word_that_is_not_yes_or_no_is_named(course):
    wb = load_workbook(course)
    wb["Topics"]["B2"].value = "partly"
    wb.save(course)
    with pytest.raises(InputError, match="Topics!B2"):
        load_course(course)


def test_a_course_file_of_an_earlier_mateen_still_works(course):
    wb = load_workbook(course)
    del wb["Topics"]
    wb.save(course)
    assert load_course(course).report.topics == () and review.view(course)["topics"] == []
    review.cover_rest(course)
    review.add(course, "topics")
    assert [t.covered for t in load_course(course).report.topics] == [True, False]
    review.change(course, "clos", 2, "plo", "K1")


def test_the_text_file_takes_them_too(files):
    files.write_course(files.course.read_text() + '\n[[topics]]\ntopic = "Trees"\ncovered = false\nimpact = "Small"\n[[topics]]\ntopic = "Stacks"\n')
    assert load_course(files.course).report.topics == (Topic("Trees", False, None, "Small"), Topic("Stacks"))
    files.edit_course("covered = false", 'covered = "no"')
    with pytest.raises(InputError, match="covered"):
        load_course(files.course)


# --- The report and the official form


def outputs(files, tmp_path, topics, tongue="en"):
    files.write_grades(GOLDEN_ROWS)
    files.write_course(files.course.read_text() + topics)
    course = load_course(files.course)
    results = evaluate(course, load_grades(files.grades, course)[0])
    write_report(tmp_path / "r.docx", course, results)
    left = fill_form(make_form(tmp_path / "f.docx", tongue), tmp_path / "filled.docx", course, results)
    tables = []
    for name, head in (("r", "Topic"), ("filled", ("Topic", "الموضوعات"))):
        tables.append(next(rows for t in Document(tmp_path / f"{name}.docx").tables if (rows := [[c.text for c in r.cells] for r in t.rows])[0][0] in head and len(rows[0]) == 4))
    return *tables, left


SAID = '\n[[topics]]\ntopic = "Trees"\ncovered = false\nreason = "Holidays"\nimpact = "Small"\ninstead = "A video"\n[[topics]]\ntopic = "Stacks"\ncovered = true\n'


def test_only_what_was_not_covered_is_told(files, tmp_path):
    report, form, left = outputs(files, tmp_path, SAID)
    assert report[1:] == [["Trees", "Holidays", "Small", "A video"]]
    assert form[1] == ["Trees", "Holidays", "Small", "A video"] and not any("".join(r) for r in form[2:])
    assert "topics" not in left


def test_what_the_instructor_did_not_say_stays_open(files, tmp_path):
    report, form, left = outputs(files, tmp_path, SAID.replace('reason = "Holidays"\n', "") + '[[topics]]\ntopic = "Graphs"\n')
    assert report[1:] == [["Trees", TODO, "Small", "A video"], [TODO] * 4]
    assert form[1] == ["Trees", TODO, "Small", "A video"] and form[2] == [TODO] * 4 and "topics" in left


@pytest.mark.parametrize(("tongue", "none", "why"), [("en", "None", "All topics were covered"), ("ar", "لا يوجد", "غُطّيت كل الموضوعات")])
def test_all_covered_is_said(files, tmp_path, tongue, none, why):
    report, form, left = outputs(files, tmp_path, SAID.replace("covered = false", "covered = true"), tongue)
    assert report[1:] == [["None", "All topics were covered", "-", "-"]]
    assert form[1] == [none, why, "-", "-"] and "topics" not in left


def test_more_topics_than_rows_in_the_form(files, tmp_path):
    many = "".join(SAID[: SAID.index("\n[[topics]]", 5)].replace("Trees", f"Topic {n}") for n in range(7))
    _, form, _ = outputs(files, tmp_path, many)
    assert [r[0] for r in form[1:]] == [f"Topic {n}" for n in range(7)]


def test_nothing_said_is_left_to_the_instructor(files, tmp_path):
    report, form, left = outputs(files, tmp_path, "")
    assert report[1:] == [[TODO] * 4] and "topics" in left


# --- In the window


def test_the_page_marks_the_rest_as_covered(course):
    app = App()
    app._open_course(course)
    app.review()
    assert [t["covered"] for t in app.cover_rest()["topics"]] == ["yes"] * 3
