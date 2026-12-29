"""An exam that the instructor wrote, looked over before it is printed. What it says must be right: a false alarm costs trust."""

import time
from types import SimpleNamespace

import pytest
from docx import Document
from docx.enum.text import WD_COLOR_INDEX

import mateen.app as window
from mateen.app import App
from mateen.examcheck import KINDS, OwnExam

HEAD = ["Example University", "DS2221 Data Structures", "Student name: ........  Student ID: ........"]
COURSE = {
    "code": "DS2221", "year": "2026-2027",
    "outcomes": [{"code": "1.1", "text": "Explain core structures", "in": [], "by": ["Midterm exam"]},
                 {"code": "2.1", "text": "Choose a structure", "in": [], "by": ["Midterm exam", "Final exam"]},
                 {"code": "2.2", "text": "Analyse the cost of code", "in": [], "by": ["Final exam"]}],
    "assessments": [{"name": "Midterm exam", "weight": "40"}, {"name": "Final exam", "weight": "60"}],
}  # fmt: skip


def write(path, *lines, head=HEAD):
    doc = Document()
    for line in (*head, *lines):
        doc.add_paragraph(line)
    doc.save(path)
    return path


@pytest.fixture
def own():
    made = OwnExam("absent", SimpleNamespace(entries=list, turn=0))
    yield made
    made.close()


def seen(own, tmp_path, *lines, course=None, head=HEAD, name="paper.docx"):
    own.take(write(tmp_path / name, *lines, head=head), course)
    got = own.status(course)
    assert not got["why"], got["why"]
    return got


def kinds(got):
    return sorted([f["kind"] for f in got["paper"]] + [f["kind"] for q in got["questions"] for f in q["finds"]])


CHOICE = ["Q1. Which structure is first in, first out? (2 marks)", "A) Stack", "B) Queue", "C) Tree", "D) Graph"]
ESSAY = "Q2. Explain how a hash table finds a value and what a collision is. (4 marks)"


def test_a_good_paper_has_nothing_to_say(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, "Total: 6 marks")
    assert kinds(got) == [] and got["total"] == "6" and [q["label"] for q in got["questions"]] == ["Q1", "Q2"]


def test_a_good_arabic_paper_too(own, tmp_path):
    got = seen(own, tmp_path, "السؤال الأول: أي بنية يخرج منها أول عنصر دخل؟ (درجتان)", "أ) المكدس", "ب) الطابور", "ج) الشجرة", "د) الرسم البياني",
               "السؤال الثاني: اشرح كيف يعمل جدول التجزئة وما هو التصادم. (4 درجات)", "المجموع: 6 درجات", head=["اسم الطالب: ....... الرقم الجامعي: ......"])  # fmt: skip
    assert kinds(got) == [] and got["total"] == "6"


# --- What must be put right


def test_marks_that_do_not_add_up(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, "Total: 10 marks")
    assert [(f["kind"], f["say"], f["must"]) for f in got["paper"]] == [("total", ["10", "6"], True)]


def test_a_question_without_marks_and_a_number_left_out(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, "Q3. Explain how a hash table finds a value.")
    assert [f["kind"] for f in got["questions"][1]["finds"]] == ["skipped", "nomarks"]


def test_a_number_used_twice(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, "Q2. Describe two ways to visit the nodes of a tree. (3 marks)")
    assert kinds(got) == ["number"] and got["questions"][2]["finds"][0]["say"] == ["Q2"]


def test_sections_may_begin_again_at_one(own, tmp_path):
    assert kinds(seen(own, tmp_path, *CHOICE, ESSAY, "Section B", "Q1. Describe two ways to visit the nodes of a tree. (3 marks)")) == []


@pytest.mark.parametrize("line", ["Answer: B", "Correct answer: Queue", "Ans: B) Queue", "الإجابة: ب", "الإجابة الصحيحة: الطابور"])
def test_an_answer_left_in_the_paper(own, tmp_path, line):
    got = seen(own, tmp_path, *CHOICE, line, ESSAY)
    assert kinds(got) == ["answer"] and got["questions"][0]["finds"][0]["must"]


@pytest.mark.parametrize("line", ["Answer: ______", "Answer: ........", "الإجابة:", "Answer all parts in the answer book."])
def test_a_place_for_the_answer_is_not_an_answer(own, tmp_path, line):
    assert kinds(seen(own, tmp_path, *CHOICE, line, ESSAY)) == []


@pytest.mark.parametrize("how", ["highlight", "bold", "color"])
def test_the_right_option_marked_by_its_look(own, tmp_path, how):
    from docx.shared import RGBColor

    path = write(tmp_path / "p.docx", *CHOICE, ESSAY)
    doc = Document(path)
    run = next(p for p in doc.paragraphs if p.text == "B) Queue").runs[0]
    if how == "highlight":
        run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    elif how == "bold":
        run.bold = True
    else:
        run.font.color.rgb = RGBColor(255, 0, 0)
    doc.save(path)
    own.take(path, None)
    got = own.status(None)
    assert kinds(got) == ["marked"] and got["questions"][0]["finds"][0]["say"] == ["B"]


def test_options_that_all_look_the_same_are_fine(own, tmp_path):
    path = write(tmp_path / "p.docx", *CHOICE, ESSAY)
    doc = Document(path)
    for p in doc.paragraphs:
        if p.text[1:2] == ")":
            p.runs[0].bold = True
    doc.save(path)
    own.take(path, None)
    assert kinds(own.status(None)) == []


def test_the_same_option_twice(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE[:3], "C) queue.", "D) Graph", ESSAY)
    assert kinds(got) == ["option"] and got["questions"][0]["finds"][0]["say"] == ["B", "C"]


def test_options_that_differ_in_a_sign_or_a_capital_are_not_the_same(own, tmp_path):
    got = seen(own, tmp_path, "Q1. What does the loop print? (2 marks)", "A) x + 1", "B) x - 1", "C) X + 1", "D) x+1;", ESSAY)
    assert kinds(got) == []


def test_options_on_one_line(own, tmp_path):
    got = seen(own, tmp_path, "Q1. Which is first in, first out? (2 marks)", "A) Stack   B) Queue   C) Queue   D) Tree", ESSAY)
    assert kinds(got) == ["option"]


def test_a_letter_left_out(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE[:3], "D) Graph", ESSAY)
    assert kinds(got) == ["letter"]


def test_options_lettered_by_word(own, tmp_path):
    doc = Document()
    for line in HEAD:
        doc.add_paragraph(line)
    doc.add_paragraph("Q1. Which is first in, first out? (2 marks)")
    for text in ("Stack", "Queue", "Stack"):
        doc.add_paragraph(text, style="List Number 2")
    doc.add_paragraph(ESSAY)
    doc.save(tmp_path / "w.docx")
    own.take(tmp_path / "w.docx", None)
    assert kinds(own.status(None)) == ["option"]


def test_lines_of_code_are_not_options(own, tmp_path):
    got = seen(own, tmp_path, "Q1. What does this print? (4 marks)", "for (int i = 0; i < 3; i++) {", "print(i);", "}", "}", "print(i);", ESSAY)
    assert kinds(got) == []


# --- What to look at


def test_the_same_question_twice(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, ESSAY.replace("Q2", "Q3"))
    assert kinds(got) == ["same"] and got["questions"][2]["finds"][0]["say"] == ["Q2"]


def test_the_same_words_with_other_numbers_are_two_questions(own, tmp_path):
    got = seen(own, tmp_path, "Q1. Convert the decimal number 45 to binary and show all of your steps. (2 marks)",
               "Q2. Convert the decimal number 87 to binary and show all of your steps. (2 marks)")  # fmt: skip
    assert kinds(got) == []


def test_parts_of_one_question_share_its_words(own, tmp_path):
    got = seen(own, tmp_path, "Q1. A clinic keeps records of its doctors and of its patients in one table.", "a) Name the key. (2 marks)", "b) Name the type. (2 marks)")
    assert kinds(got) == [] and len(got["questions"]) == 2


def test_hints_about_choice_questions(own, tmp_path):
    got = seen(own, tmp_path, "Q1. Which of these is not a linear structure? (2 marks)", "A) Stack", "B) Queue", "C) Tree", "D) All of the above", ESSAY)
    assert kinds(got) == ["all", "negative"] and not any(f["must"] for f in got["questions"][0]["finds"])
    assert kinds(seen(own, tmp_path, "Q1. Which of these is NOT a linear structure? (2 marks)", *CHOICE[1:], ESSAY)) == []


def test_a_question_with_fewer_options_than_the_rest(own, tmp_path):
    lines = [x for n in (1, 2, 3) for x in (f"Q{n}. Which structure fits case number {n}? (1 mark)", *CHOICE[1:])]
    got = seen(own, tmp_path, *lines[:-1])
    assert kinds(got) == ["fewer"] and got["questions"][2]["finds"][0]["say"] == ["3", "4"]


def test_a_word_written_twice(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, "Q2. Explain how the the table finds a value. (4 marks)")
    assert kinds(got) == ["word"] and got["questions"][1]["finds"][0]["say"] == ["the the"]


def test_the_top_of_the_paper(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, course=COURSE, head=["CS3315 Databases, First semester 2024-2025"])
    assert [(f["kind"], f["say"]) for f in got["paper"] if f["kind"] != "uncovered"] == [("noname", []), ("year", ["2024, 2025", "2026-2027"]), ("code", ["CS3315", "DS2221"])]
    assert "year" not in kinds(seen(own, tmp_path, *CHOICE, course=COURSE, head=["DS 2221", "Name: ....", "12/1/2027"]))


def test_a_file_that_is_the_model_answer(own, tmp_path):
    assert "key" in kinds(seen(own, tmp_path, *CHOICE, ESSAY, head=["Model answers", *HEAD]))


@pytest.mark.parametrize("line", [
    "What happens when the key is not found in a table of size ten? (4 marks)",
    "Which method is best when the size is not known? (4 marks)",
    "Explain why Mateen is said to be a nonlinear structure. (4 marks)",
    "If a) the list is empty, b) it is full or c) it is sorted, what does the method return? (4 marks)",
    "Solve it, then write (True) or (False) beside each line. (4 marks)",
    "Give the running time T(F) (4 marks)",
])  # fmt: skip
def test_no_false_alarm(own, tmp_path, line):
    assert kinds(seen(own, tmp_path, *CHOICE, *[x.replace("Q1", "Q2") for x in CHOICE], f"Q3. {line}")) in (["same"], [])


@pytest.mark.parametrize("code", ["    total = total / 2", "total = 0", "total += 5;", "Total = total + 5"])
def test_code_about_a_total_is_not_the_total_of_the_paper(own, tmp_path, code):
    assert kinds(seen(own, tmp_path, *CHOICE, "Q2. What does this program print at the end? (4 marks)", code, "print(total)", "Total: 6 marks")) == []
    assert kinds(seen(own, tmp_path, *CHOICE, ESSAY, "Total = 10 marks")) == ["total"]


def test_an_outcome_is_strange_only_beside_a_course(own, tmp_path):
    assert kinds(seen(own, tmp_path, *CHOICE, "Q2. Explain a hash table. [CLO 1.1] (4 marks)")) == []


def test_parts_of_an_essay_are_not_options(own, tmp_path):
    lines = [x for n in (1, 2) for x in (f"Q{n}. Which structure fits case number {n}? (1 mark)", *CHOICE[1:])]
    got = seen(own, tmp_path, *lines, "Q3. For a hash table: (6 marks)", "a) Define it.", "b) Explain a collision.", "c) Define it.")
    assert kinds(got) == []


@pytest.mark.parametrize("line", ["Answer: True or False", "Answer: A  B  C  D", "Answer: I ______", "ضع علامة (صح) أو (خطأ)"])
def test_an_answer_to_be_chosen_is_not_given_away(own, tmp_path, line):
    assert kinds(seen(own, tmp_path, "Q1. A stack is first in, first out. (1 mark)", line, ESSAY)) == []


@pytest.mark.parametrize("end", ["(True)", "( خطأ )", "(✓)"])
def test_a_statement_with_its_answer(own, tmp_path, end):
    assert kinds(seen(own, tmp_path, f"Q1. A stack is last in, first out. (1 mark) {end}", ESSAY)) == ["answer"]


def test_a_pdf_and_a_header(own, tmp_path):
    import shutil
    import subprocess

    path = write(tmp_path / "p.docx", *CHOICE, ESSAY, "Total: 10 marks", head=[])
    doc = Document(path)
    doc.sections[0].header.paragraphs[0].text = "Student name: ......"
    doc.save(path)
    own.take(path, None)
    assert kinds(own.status(None)) == ["total"]
    if not shutil.which("soffice"):
        pytest.skip("no LibreOffice to make the PDF with")
    subprocess.run(["soffice", f"-env:UserInstallation={(tmp_path / 'lo').as_uri()}", "--headless", "--convert-to", "pdf", "--outdir", str(tmp_path), str(path)], check=True, capture_output=True, timeout=110)
    own.take(tmp_path / "p.pdf", None)
    got = own.status(None)
    assert not got["why"] and "total" in kinds(got) and len(got["questions"]) == 2


# --- Asked before


def test_a_question_of_an_earlier_exam(own, tmp_path):
    own.take(write(tmp_path / "new.docx", *CHOICE, ESSAY), None)
    own.earlier([write(tmp_path / "old.docx", "Q1. Something else that was asked. (1 mark)", ESSAY.replace("(4 marks)", "(10 marks)"))])
    got = own.status(None)
    assert kinds(got) == ["before"] and got["questions"][1]["finds"][0]["say"] == ["old.docx", "Q2"] and got["earlier"] == ["old.docx"]


def test_a_question_of_the_bank(tmp_path):
    entry = {"kind": "choice", "question": "Which structure is first in, first out?", "options": ["Queue", "Stack", "Graph", "Tree"], "used": ["2026-03-01"], "course": "DS"}
    own = OwnExam("absent", SimpleNamespace(entries=lambda: [entry], turn=1))
    got = seen(own, tmp_path, *CHOICE, ESSAY)
    assert kinds(got) == ["bank"] and got["questions"][0]["finds"][0]["say"] == ["2026-03-01"]


# --- Outcomes


def test_what_the_exam_measures(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, course=COURSE, name="Midterm exam.docx")
    assert got["for"] == "Midterm exam" and got["open"] == 2
    assert "uncovered" not in kinds(got)  # nobody said yet what the questions measure
    a, b = (q["id"] for q in got["questions"])
    assert own.outcome(a, "1.1", COURSE) == own.outcome(b, "2.2", COURSE) == ""
    got = own.status(COURSE)
    assert got["cover"] == {"1.1": [1, "2", 33], "2.2": [1, "4", 67]} and got["open"] == 0
    assert [(f["kind"], f["say"]) for f in got["paper"]] == [("uncovered", ["2.1"])]
    assert [(f["kind"], f["say"]) for f in got["questions"][1]["finds"]] == [("elsewhere", ["2.2", "Final exam"])]
    assert own.outcome(a, "9.9", COURSE) == own.outcome("x", "1.1", COURSE) == "value"


def test_codes_written_on_the_paper(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, "Q2. Explain a hash table. [CLO 1.1] (4 marks)", "Q3. Compare a list and a tree. [CLO 7.7] (4 marks)", course=COURSE)
    assert got["questions"][1]["outcome"] == "1.1" and got["questions"][1]["sure"]
    assert [f["kind"] for f in got["questions"][2]["finds"]] == ["strange"]


def test_a_file_with_several_exams_shows_the_one_asked_for(own, tmp_path):
    got = seen(own, tmp_path, "Midterm exam", *CHOICE, "Final exam", ESSAY.replace("Q2", "Q1"), course=COURSE)
    assert len(got["questions"]) == 2
    own.assess("Final exam", COURSE)
    assert [q["text"][:3] for q in own.status(COURSE)["questions"]] == ["Q1."] and own.assess("Nothing", COURSE) == "value"


# --- The file


def test_an_edited_file_is_read_again_and_the_choices_stay(own, tmp_path):
    got = seen(own, tmp_path, *CHOICE, ESSAY, "Total: 10 marks", course=COURSE)
    own.outcome(got["questions"][1]["id"], "1.1", COURSE)
    assert own.again(COURSE) is False
    time.sleep(0.01)
    write(tmp_path / "paper.docx", *CHOICE, ESSAY, "Total: 6 marks")
    assert own.again(COURSE) is True
    got = own.status(COURSE)
    assert "total" not in kinds(got) and got["questions"][1]["outcome"] == "1.1"
    (tmp_path / "paper.docx").unlink()
    assert own.again(COURSE) is False and own.status(COURSE)["questions"]  # what was read stays


def test_a_file_that_is_not_an_exam(own, tmp_path):
    own.take(write(tmp_path / "x.docx", "Only words here"), None)
    got = own.status(None)
    assert "no questions were found" in got["why"] and got["questions"] == [] and str(tmp_path) not in got["why"]


def test_in_the_app(tmp_path, monkeypatch):
    app = App(engine="absent")
    app._ask = lambda kind: str(write(tmp_path / "Mid.docx", *CHOICE, ESSAY, "Total: 9 marks"))
    got = app.pick("own")["own"]
    assert got["file"] == "Mid.docx" and kinds(got) == ["total"]
    opened = []
    monkeypatch.setattr(window, "_open", opened.append)
    app.open_file("own")
    assert opened == [tmp_path / "Mid.docx"]
    assert app.own_clear()["own"]["file"] == ""
    app._close()


def test_the_model_proposes_the_outcomes(tmp_path, monkeypatch):
    from mateen import examcheck

    class Local:
        def __init__(self, *a): ...
        def __enter__(self): return self
        def __exit__(self, *a): ...
        def stop(self): ...
        def link(self, outcomes, question, schema, seed):
            enum = next(iter(schema["properties"].values())).get("enum", [])
            return {"answer": "yes"} if "yes" in enum else {"outcome": "2.1", "sure": 0.99}

    monkeypatch.setattr(examcheck, "LocalModel", Local)
    own = OwnExam("absent", SimpleNamespace(entries=list, turn=0))
    got = seen(own, tmp_path, *CHOICE, ESSAY, course=COURSE)
    own.outcome(got["questions"][0]["id"], "1.1", COURSE)
    own.link(tmp_path / "m.gguf", COURSE)
    own.close()
    got = own.status(COURSE)
    assert [(q["outcome"], q["sure"]) for q in got["questions"]] == [("1.1", True), ("2.1", False)] and got["progress"] is None
    assert got["open"] == 1  # a proposal waits for the instructor
    own.outcome(got["questions"][1]["id"], "", COURSE)
    assert own.status(COURSE)["questions"][1]["outcome"] == ""
    own.forget()  # another course has other outcomes
    assert [q["outcome"] for q in own.status(COURSE)["questions"]] == ["", ""]


def test_a_course_opened_after_the_paper_is_used(own, tmp_path):
    own.take(write(tmp_path / "Midterm exam.docx", *CHOICE, "Q2. Explain a hash table. [CLO 1.1] (4 marks)"), None)
    assert own.status(None)["for"] == "" and own.again(COURSE) is True
    got = own.status(COURSE)
    assert got["for"] == "Midterm exam" and got["questions"][1]["outcome"] == "1.1" and "strange" not in kinds(got)


def test_the_page_has_words_for_every_kind():
    text = window.page().split("const OWN={")[1].split("\n};")[0]
    for kind in KINDS:
        assert f"{kind}:" in text, kind
