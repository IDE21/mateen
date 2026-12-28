"""Who is counted for an outcome, and papers whose questions the student chooses from."""

import json
from fractions import Fraction

import pytest
from conftest import GOLDEN_ROWS, HEADER
from docx import Document
from openpyxl import load_workbook

from mateen.app import App
from mateen.assessment import evaluate
from mateen.audit import write_audit
from mateen.inputs import load_course, load_grades
from mateen.intake import read_questions
from mateen.last import _share
from mateen.matrix import write_matrix
from mateen.model import InputError
from mateen.report import write_report
from mateen.review import change, view
from mateen.roster import load_roster
from mateen.sections import Section
from mateen.template import write_template
from test_check import fill, make
from test_matrix import check_matches_engine

HEAD = [*HEADER, "f3"]


def given(files, rows, header=HEADER):
    files.write_grades(rows, header)
    course = load_course(files.course)
    return course, load_grades(files.grades, course)


@pytest.fixture
def choice(files):
    """A final of three questions of 30 marks, of which the student answers two."""
    files.edit_course('name = "Final exam"\nweight = 60', 'name = "Final exam"\nweight = 60\ncounts = 60')
    files.write_course(files.course.read_text() + '\n[[items]]\nid = "f3"\nassessment = "final"\nmax = 30\nclo = "2.1"\n')
    return files


def problems(files, rows, header=HEAD):
    with pytest.raises(InputError) as e:
        given(files, rows, header)
    return e.value.problems


# --- Who is counted


def test_an_excused_student_is_counted_and_every_file_says_so(files, tmp_path):
    course, (students, _) = given(files, GOLDEN_ROWS)
    results = evaluate(course, students)
    assert (results.started, results.completed, results.excused) == (6, 4, 1)
    write_audit(tmp_path / "audit.json", course, results, [files.course, files.grades], students)
    write_report(tmp_path / "report.docx", course, results)
    said = ("5 of 6 students are counted for the outcomes. Not counted: 1 Withdrawn. 1 student with an excused item is graded Incomplete "
            "but still counted, on the other items only.")  # fmt: skip
    audit = json.loads((tmp_path / "audit.json").read_text(encoding="utf-8"))
    assert audit["students_counted"] == said
    assert "whose status is withdrawn, denied, in progress or incomplete" in audit["rule"]
    doc = Document(tmp_path / "report.docx")
    assert any(said in p.text for p in doc.paragraphs)
    assert "60.0%\n(3 of 5)" in [c.text for t in doc.tables for r in t.rows for c in r.cells]


def test_a_student_who_is_incomplete_by_status_is_named_as_left_out(files, tmp_path):
    course, (students, _) = given(files, [*GOLDEN_ROWS, ["S7", "incomplete"]])
    write_audit(tmp_path / "a.json", course, evaluate(course, students), [files.course, files.grades], students)
    assert "Not counted: 1 Withdrawn, 1 Incomplete." in json.loads((tmp_path / "a.json").read_text())["students_counted"]


def test_the_next_report_reads_a_share_with_its_count():
    assert _share("70.6%\n(24 of 34)") == Fraction("0.706") == _share("70.6%")
    assert _share("70.6% of 34") is None


# --- Papers with a choice


def test_a_question_that_was_not_chosen_costs_nothing(choice):
    course, (students, _) = given(choice, [["S1", None, 20, 20, 30, 30, "not chosen"], ["S2", None, 20, 20, 30, "Not Chosen", 30]], HEAD)
    results = evaluate(course, students)
    assert (results.distribution["A+"], results.completed) == (2, 2)
    assert [(c.achieved, c.counted) for c in results.clos] == [(2, 2), (2, 2)]


def test_marks_of_a_choice_paper_weigh_what_the_paper_counts(choice):
    # 20 + 20 of 40, then 15 of 30 and 30 of 30: 40 + 45 = 85
    course, (students, _) = given(choice, [["S1", None, 20, 20, 15, 30, "not chosen"]], HEAD)
    assert evaluate(course, students).distribution["B+"] == 1


def test_a_blank_that_must_be_the_question_left_out_is_taken_as_such(choice):
    course, (students, warnings) = given(choice, [["S1", None, 20, 20, 30, 30, None], ["S2", None, 20, 20, None, 30, 30]], HEAD)
    assert [s.scores["f3"] for s in students] == ["not chosen", 30]
    assert students[1].scores["f1"] == "not chosen"
    assert warnings == [f"{choice.grades.name}: 2 empty cells were read as questions that the student did not choose."]


def test_an_absent_student_needs_no_choice(choice):
    course, (students, _) = given(choice, [["S1", None, 20, 20, "absent", "absent", "absent"]], HEAD)
    results = evaluate(course, students)
    assert results.distribution["F"] == 1
    assert [c.achieved for c in results.clos] == [0, 0]


def test_too_many_or_too_few_answers_are_named(choice):
    where = f"{choice.grades.name} Grades!E2: "
    assert problems(choice, [["S1", None, 20, 20, 30, 30, 30]]) == [f'{where}this paper counts 60 marks, but the questions of this student carry 90. Write "not chosen" for what does not count.']
    assert problems(choice, [["S1", None, 20, 20, 30, "not chosen", "not chosen"]]) == [f"{where}this paper counts 60 marks, but the questions of this student carry 30. Write 0 for a question that was due and not answered."]
    assert len(problems(choice, [["S1", None, 20, 20, 30, None, None]])) == 2


def test_not_chosen_needs_a_paper_with_a_choice(files):
    assert "must be a number" in problems(files, [["S1", None, 20, "not chosen", 30, 30]], HEADER)[0]


@pytest.mark.parametrize("counts, said", [("100", "it counts 100 marks, but its questions carry only 90."), ("50", "it counts 50 of 90 marks, but no questions make up the 40 left out. Check the marks.")])
def test_marks_that_cannot_be_counted(choice, counts, said):
    choice.edit_course("counts = 60", f"counts = {counts}")
    with pytest.raises(InputError) as e:
        load_course(choice.course)
    assert e.value.problems == [f"{choice.course.name}: assessment final: {said}"]


def test_counting_every_mark_is_no_choice(files):
    files.edit_course("weight = 60", "weight = 60\ncounts = 60")
    assert load_course(files.course).assessments[1].counts is None


def test_the_matrix_of_a_choice_paper_matches(choice, tmp_path, recalc):
    rows = [["S1", None, 20, 20, 30, 24, "not chosen"], ["S2", None, 16, 10, "not chosen", 30, 17], ["S3", None, 15, 20, "absent", "absent", "absent"],
            ["S4", None, 5, 20, 30, "not chosen", 23], ["S5", None, 20, 14, "excused", 24, "not chosen"], ["S6", "withdrawn"]]  # fmt: skip
    course, (students, _) = given(choice, rows, HEAD)
    results = evaluate(course, students)
    write_matrix(tmp_path / "matrix.xlsx", course, students, results)
    check_matches_engine(recalc(tmp_path / "matrix.xlsx"), results)
    assert results.clos[0].counted == 5


def test_the_empty_grade_file_says_how(choice, tmp_path):
    course = load_course(choice.course)
    write_template(tmp_path / "g.xlsx", course)
    wb = load_workbook(tmp_path / "g.xlsx")
    rules = {str(r.sqref).split(":")[0]: r.formula1 for r in wb["Grades"].data_validations.dataValidation}
    assert 'E2="not chosen"' in rules["E2"] and "not chosen" not in rules["C2"]
    assert any("Final exam: 60 of 90 marks count" in str(r[0].value) for r in wb["Guide"].iter_rows())


def test_a_list_with_totals_of_a_choice_paper(choice, tmp_path):
    choice.write_grades([["4401", 40, 55]], ["student id", "Midterm exam", "Final exam"], "List")
    students, notes = load_roster(choice.grades, load_course(choice.course))
    assert students[0].totals == {"mid": 40, "final": 55}


# --- Reading a paper with a choice, and asking what it counts

FIVE = [f"Question {n}: Explain topic {n} in your own words. (10 marks)" for n in range(1, 6)]
NOTE = "Students may leave out some questions of this paper. Type the marks that count beside its assessment."


@pytest.fixture
def read(tmp_path):
    def _read(*lines):
        doc = Document()
        for line in lines:
            doc.add_paragraph(line)
        doc.save(tmp_path / "final.docx")
        return read_questions(tmp_path / "final.docx", ["Final exam"], ["1.1"])

    return _read


@pytest.mark.parametrize("line", [
    "Answer four of the following five questions.", "Attempt 4 questions", "Answer any four questions.", "Answer FOUR (4) questions only", "Solve 4 out of 5 problems.",
    "Choose four questions and answer them.", "Attempt any 4 of the following", "Instructions: closed book. Answer only four questions.",
    "أجب عن أربعة من الأسئلة التالية", "أجب عن أربعة أسئلة فقط", "أجِب عن ٤ أسئلة", "اختر أربعة من الأسئلة التالية وأجب عنها", "أجب عن سؤالين من الأسئلة التالية", "أجيبي عن أي أربعة أسئلة", "اجب على سؤال واحد فقط",
])  # fmt: skip
def test_a_choice_in_usual_words(read, line):
    assert [q.note for q in read(line, *FIVE)] == [NOTE] * 5


@pytest.mark.parametrize("line", [
    "Answer all questions.", "Answer the following five questions.", "Answer all 5 questions", "Answer 5 questions.", "Choose one of the following answers for each question.", "Choose only one answer.",
    "أجب عن جميع الأسئلة", "أجب عن الأسئلة الخمسة التالية", "أجب عن خمسة أسئلة", "اختر واحدة من الإجابات التالية", "اختر إجابة واحدة فقط", "أجب عن الأسئلة التالية",
])  # fmt: skip
def test_no_choice_where_every_question_is_due(read, line):
    assert [q.note for q in read(line, *FIVE)] == [""] * 5


def test_a_choice_in_a_later_section(read):
    assert read(*FIVE[:2], "Section B: answer two of the following three questions", *FIVE[2:])[0].note == NOTE
    assert read(*FIVE[:2], "Choose any one of the answers", *FIVE[2:])[0].note == ""


def test_the_total_on_the_paper_is_told(read):
    assert read("Total: 40 marks", "Answer four of the five questions.", *FIVE)[0].note == f"{NOTE} The paper's total is 40 marks."


@pytest.fixture
def book(tmp_path):
    """A course file whose midterm lets the student choose."""
    path = tmp_path / "course.xlsx"
    make(path)
    fill(path)
    wb = load_workbook(path)
    for row in wb["Questions"].iter_rows(min_row=2):
        if row[1].value == "Midterm exam":
            row[6].value = NOTE
    wb.save(path)
    return path


def test_the_course_waits_until_the_marks_that_count_are_typed(book):
    with pytest.raises(InputError) as e:
        load_course(book)
    row = next(a["row"] for a in view(book)["assessments"] if a["name"] == "Midterm exam")
    assert e.value.problems == [f"{book.name} Assessments!F{row}: students may leave out some questions of this assessment. Type how many of its marks count."]
    marks = [float(q["marks"]) for q in view(book)["questions"] if q["assessment"] == "Midterm exam"]
    change(book, "assessments", row, "counts", str(sum(marks) - marks[0]))
    seen = view(book)
    assert not any("leave out" in q["note"] for q in seen["questions"])
    assert all(q["checked"] for q in seen["questions"]) and seen["course"]["checked"]["value"] == "yes"
    assert next(a for a in load_course(book).assessments if a.name == "Midterm exam").counts == sum(marks) - marks[0]


def test_a_course_file_from_before_opens_and_takes_the_marks_that_count(book):
    wb = load_workbook(book)
    wb["Assessments"].delete_cols(6)
    for row in wb["Questions"].iter_rows(min_row=2):
        row[6].value = None
    wb.save(book)
    assert all(a.counts is None for a in load_course(book).assessments)
    change(book, "assessments", 3, "counts", "999")
    assert load_workbook(book)["Assessments"]["F1"].value == "Marks that count"
    with pytest.raises(InputError, match="counts 999 marks"):
        load_course(book)


# --- A report on the page is of the files on the page


@pytest.fixture
def done(files):
    app = App()
    app._files.update(course=files.course, grades=files.grades)
    app._approved = True
    app.start()
    app._thread.join()
    assert app.status()["phase"] == "done"
    return app


def test_other_marks_take_the_old_results_away(done, files, tmp_path):
    made, folder = done.status()["outputs"], done._out
    other = tmp_path / "other.xlsx"
    other.write_bytes(files.grades.read_bytes())
    done._ask = lambda kind: str(other)
    seen = done.pick("grades")
    assert (seen["files"]["grades"], seen["phase"], seen["outputs"], seen["results"]) == ("other.xlsx", "review", [], [])
    assert not done.course_file()["ready"] and done.suggestions() is None
    assert seen["approved"] and seen["ready"]  # the next step is to start again
    assert all((folder / n).exists() for n in made)


@pytest.mark.parametrize("change", ["add", "name", "drop", "excel"])
def test_every_change_of_the_marks_does(done, files, tmp_path, change):
    done._sections = [Section("02", tmp_path / "b.xlsx")]
    done._used = done._inputs()
    assert done.status()["results"]
    if change == "excel":
        files.write_grades(GOLDEN_ROWS[:3])
    elif change == "name":
        done.section_name(0, "09")
    elif change == "drop":
        done.section_drop(0)
    else:
        done._sections.append(Section("03", tmp_path / "c.xlsx"))
    assert (done.status()["phase"], done.status()["results"]) == ("review", [])


def test_the_same_files_keep_their_results(done):
    assert done.status()["results"] and done.status()["results"] and done.course_file()["ready"]


def test_the_page_gets_the_count_beside_each_share(done):
    assert [r["count"] for r in done.status()["results"]] == [[3, 5], [4, 5]]
