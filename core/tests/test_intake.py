import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from mateen.intake import measured_by, read_questions, read_specification
from mateen.model import InputError

W = nsdecls("w")


def table(doc, rows):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    for row in rows:
        for cell, value in zip(t.add_row().cells, row, strict=True):
            cell.text = value
    return t


ENGLISH = {
    "clos": [
        ["Code", "Course Learning Outcomes", "Code of PLOs aligned with the program", "Teaching Strategies", "Assessment Methods"],
        ["1.0", "Knowledge and understanding", "", "", ""],
        ["1.1", "Explain keys", "K1", "Lectures", "Exam"],
        ["1.2", "", "", "", ""],
        ["2.0", "Skills", "", "", ""],
        ["CLO 2.1", "Write SQL", "S2", "Labs", "Exam"],
    ],
    "marks": [
        ["No", "Assessment Activities *", "Assessment timing (in week no)", "Percentage of Total Assessment Score"],
        ["1.", "Midterm exam", "7", "40%"],
        ["2.", "Final exam", "16", "60"],
        ["", "Total", "", "100%"],
    ],
}  # fmt: skip
ARABIC = {
    "clos": [
        ["الرمز", "نواتج التعلم", "رمز ناتج التعلم المرتبط بالبرنامج", "استراتيجيات التدريس", "طرق التقييم"],
        ["١.٠", "المعرفة والفهم", "", "", ""],
        ["١.١", "يشرح المفاتيح", "ع١", "محاضرات", "اختبار"],
        ["٢.١", "يكتب جمل SQL", "م٢", "معمل", "اختبار"],
    ],
    "marks": [
        ["م", "أنشطة التقييم", "توقيت التقييم (بالأسبوع)", "النسبة من إجمالي درجة التقييم"],
        ["١", "اختبار نصفي", "٧", "٤٠٪"],
        ["٢", "اختبار نهائي", "١٦", "٦٠٪"],
        ["", "المجموع", "", "١٠٠٪"],
    ],
}


@pytest.fixture
def spec(tmp_path):
    def _spec(kind, change=lambda doc: None):
        doc = Document()
        if kind is ENGLISH:
            doc.add_paragraph("Course Title: Database Systems\tCourse Code: CS 3315")
            doc.add_paragraph("Program: Enter Program Name.")
            table(doc, [["College", "Computing"], ["Institution:", "Example University"]])
            table(doc, [["Mode of Instruction", "Contact Hours", "Percentage"], ["Traditional classroom", "45", "100%"]])
        else:
            doc.add_paragraph("اسم المقرر: قواعد البيانات")
            doc.add_paragraph("القسم العلمي: علوم الحاسب")
        table(doc, kind["clos"])
        table(doc, kind["marks"])
        change(doc)
        doc.save(tmp_path / "spec.docx")
        return read_specification(tmp_path / "spec.docx")

    return _spec


def test_english_specification(spec):
    s = spec(ENGLISH)
    assert {k: v.value for k, v in s.course.items()} == {
        "title": "Database Systems", "code": "CS 3315", "college": "Computing", "institution": "Example University",
    }  # fmt: skip
    assert [(c.code, c.domain, c.text, c.plo) for c in s.clos] == [
        ("1.1", "knowledge", "Explain keys", "K1"),
        ("2.1", "skills", "Write SQL", "S2"),
    ]
    assert [(a.name, a.weight) for a in s.assessments] == [("Midterm exam", 40), ("Final exam", 60)]
    assert s.clos[0].source == "spec.docx, table 3, row 3"


def test_arabic_specification(spec):
    s = spec(ARABIC)
    assert {k: v.value for k, v in s.course.items()} == {"title": "قواعد البيانات", "department": "علوم الحاسب"}
    assert [(c.code, c.domain, c.text, c.plo) for c in s.clos] == [
        ("1.1", "knowledge", "يشرح المفاتيح", "ع١"),
        ("2.1", "skills", "يكتب جمل SQL", "م٢"),
    ]
    assert [(a.name, a.weight) for a in s.assessments] == [("اختبار نصفي", 40), ("اختبار نهائي", 60)]


def test_text_in_form_fields_is_read(spec):
    """The national form keeps its blanks in content controls, which python-docx leaves out of .text."""

    def fill(doc):
        p = doc.add_paragraph("Department: ")
        p._p.append(parse_xml(f"<w:sdt {W}><w:sdtContent><w:r><w:t>Computer Science</w:t></w:r></w:sdtContent></w:sdt>"))

    assert spec(ENGLISH, fill).course["department"].value == "Computer Science"


def test_an_outcome_without_a_code_is_kept(spec):
    kind = {**ENGLISH, "clos": [*ENGLISH["clos"], ["", "Tune a query", "S3", "Labs", "Exam"]]}
    assert [(c.code, c.text) for c in spec(kind).clos][-1] == ("", "Tune a query")


def test_missing_tables_are_reported_not_guessed(tmp_path):
    Document().save(tmp_path / "empty.docx")
    s = read_specification(tmp_path / "empty.docx")
    assert (s.course, s.clos, s.assessments) == ({}, [], [])


@pytest.mark.parametrize("name, data", [("old.doc", b"x"), ("spec.pdf", b"%PDF"), ("bad.docx", b"not a zip")])
def test_other_files_are_refused(tmp_path, name, data):
    (tmp_path / name).write_bytes(data)
    with pytest.raises(InputError) as e:
        read_specification(tmp_path / name)
    assert name in e.value.problems[0]


NAMES = ["Quizzes", "Midterm exam", "Final exam"]


@pytest.fixture
def paper(tmp_path):
    def _paper(*lines, name="midterm.docx", names=NAMES):
        doc = Document()
        for line in lines:
            if isinstance(line, list):
                table(doc, line)
            elif isinstance(line, tuple):
                doc.add_paragraph(line[0], style=line[1])
            else:
                doc.add_paragraph(line)
        doc.save(tmp_path / name)
        return read_questions(tmp_path / name, names, ["1.1", "2.1"])

    return _paper


def test_numbered_questions(paper):
    got = paper("Answer all questions", "Q1) Define a key. (5 marks)", "Give an example.", "Question 2: Write SQL [10 pts]")
    assert [(q.label, q.assessment, q.marks, q.text) for q in got] == [
        ("Q1", "Midterm exam", 5, "Q1) Define a key. (5 marks)\nGive an example."),
        ("Q2", "Midterm exam", 10, "Question 2: Write SQL [10 pts]"),
    ]
    assert got[0].source == "midterm.docx, paragraph 2"


def test_arabic_questions(paper):
    got = paper("السؤال الأول: عرّف المفتاح (٥ درجات)", "السؤال الثاني: اكتب جملة SQL (٧٫٥ درجة)", "س٣: ارسم المخطط (10 درجات)",
                name="نهائي.docx", names=["اختبار نصفي", "اختبار نهائي"])  # fmt: skip
    assert [(q.label, q.assessment, q.marks) for q in got] == [
        ("Q1", "اختبار نهائي", 5), ("Q2", "اختبار نهائي", 7.5), ("Q3", "اختبار نهائي", 10),
    ]  # fmt: skip


def test_plain_and_word_numbering(paper):
    assert [q.label for q in paper("1. Define a key (5 marks)", "2- Write SQL (5 marks)")] == ["Q1", "Q2"]
    got = paper(("Define a key (5 marks)", "List Number"), ("Write SQL (5 marks)", "List Number"))
    assert [(q.label, q.marks) for q in got] == [("Q1", 5), ("Q2", 5)]


def test_steps_inside_a_question_are_not_questions(paper):
    got = paper("Question 1 (10 marks)", "1. Draw the diagram", "2. Convert it", "Question 2 (5 marks)")
    assert [q.label for q in got] == ["Q1", "Q2"] and "2. Convert it" in got[0].text


def test_unclear_marks_are_left_empty(paper):
    one, two, three = paper("Q1 Define a key", "Q2 Keys (5 marks) and SQL (5 marks)", "Q3 (10 marks)", "a) keys (4 marks)")
    assert (one.marks, one.note) == (None, "No marks found.")
    assert two.marks is None and "5, 5" in two.note
    assert three.marks == 10


def test_sections_name_the_assessment(paper):
    got = paper(("Quizzes: 10%", "Heading 1"), [["Item", "Question", "Marks"], ["quiz_1", "Define a key", "5"]],
                ("Final exam", "Heading 1"), "Q1 Write SQL (10 marks)", name="all.docx")  # fmt: skip
    assert [(q.label, q.assessment, q.marks, q.text) for q in got] == [
        ("quiz_1", "Quizzes", 5, "Define a key"),
        ("Q1", "Final exam", 10, "Q1 Write SQL (10 marks)"),
    ]
    assert got[0].source == "all.docx, table 1, row 2"


def test_unknown_assessment_is_left_empty(paper):
    assert paper("Q1 Define a key (5 marks)", name="exam.docx")[0].assessment == ""
    assert paper("Q1 Define (5 marks)", name="midterm.docx", names=["Midterm 1", "Midterm 2"])[0].assessment == ""


def test_outcome_written_on_the_paper(paper):
    a, b, c = paper("Q1 Define (5 marks) [CLO 1.1]", "Q2 Both (5 marks) CLO1.1, CLO2.1", "Q3 Other (5 marks) (CLO 9.9)")
    assert (a.outcome, b.outcome, c.outcome) == ("1.1", "", "")
    assert "1.1, 2.1" in b.note and "9.9" in c.note


def test_data_table_belongs_to_its_question(paper):
    got = paper("Q1 Normalise this table (5 marks)", [["Id", "City"], ["1", "Makkah"]], "Q2 Write SQL (5 marks)")
    assert len(got) == 2 and "Makkah" in got[0].text


def test_equation_is_mentioned(tmp_path, paper):
    doc = Document()
    p = doc.add_paragraph("Q1 Solve (5 marks) ")
    p._p.append(parse_xml('<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><m:r><m:t>x</m:t></m:r></m:oMath>'))
    doc.save(tmp_path / "final.docx")
    assert "equation" in read_questions(tmp_path / "final.docx", NAMES, [])[0].note


def test_no_questions(paper):
    with pytest.raises(InputError) as e:
        paper("Good luck")
    assert "midterm.docx" in e.value.problems[0]


def labels(found):
    return [(q.label, q.marks) for q in found]


def test_first_question_without_hamza(paper):
    assert labels(paper("السؤال الاول: عرف (٥ درجات)", "السؤال الثاني: اكتب (٥ درجات)")) == [("Q1", 5), ("Q2", 5)]


def test_numbers_above_ten_and_part_letters(paper):
    got = paper("السؤال العاشر: أ (٥ درجات)", "السؤال الحادي عشر: ب (٥ درجات)", "السؤال الثاني عشر: ج (٥ درجات)")
    assert [q.label for q in got] == ["Q10", "Q11", "Q12"]
    assert labels(paper("Q1a) x (5 marks)", "Q1b) y (4 marks)", "Q2 z (3 marks)")) == [("Q1a", 5), ("Q1b", 4), ("Q2", 3)]


def test_a_skipped_number_is_mentioned(paper):
    one, three = paper("Q1 x (5 marks)", "Question3", "y (5 marks)")
    assert one.note == "" and "Question 2 was not found" in three.note
    assert "Question 1 was not found" in paper("Q2 x (5 marks)")[0].note
    assert all(q.note == "" for q in paper("Q1a) x (5 marks)", "Q1b) y (4 marks)", "Q2 z (3 marks)"))


def test_cover_table_of_marks_is_not_questions(paper):
    cover = [["السؤال", "الدرجة", "الدرجة المستحقة"], ["1", "5", ""], ["السؤال الثاني", "5", ""], ["المجموع", "10", ""]]
    got = paper(cover, "السؤال الأول (٥ درجات)", "السؤال الثاني (٥ درجات)")
    assert labels(got) == [("Q1", 5), ("Q2", 5)]


def test_plain_titles_start_a_section(paper):
    got = paper("Quizzes", "Q1 a (5 marks)", "Midterm exam", "Q1 b (5 marks)", "The final step is hard", "Final Exam (40%)", "Q1 c (5 marks)", name="all.docx")
    assert [q.assessment for q in got] == NAMES
    assert "final step" in got[1].text


def test_total_of_the_paper_is_not_a_question_mark(paper):
    assert labels(paper("Q1 a (5 marks)", "Q2 b", "Total: 30 marks")) == [("Q1", 5), ("Q2", None)]
    assert labels(paper("س١ عرف", "المجموع ٣٠ درجة")) == [("Q1", None)]


@pytest.mark.parametrize("text, marks", [
    ("Q1 Given 5 points in the plane, sort them.", None), ("Q1 Sort (5 points)", 5), ("Q1 Sort 5 pts", 5),
    ("Q1 Half (1/2 mark)", None), ("س١ الحرارة ٣٠ درجة مئوية", None), ("س١ عرف (٥ درجات)", 5),
    ("Q1 Given 9 points in the plane, sort them. [5 marks]", 5),
])  # fmt: skip
def test_only_marks_are_marks(paper, text, marks):
    assert paper(text)[0].marks == marks


def test_a_row_of_labels_is_not_a_value(spec):
    found = spec(ENGLISH, lambda doc: table(doc, [["Department", "Program"], ["CS", "Computing"]])).course
    assert "department" not in found


def test_equation_in_a_question_table_is_mentioned(tmp_path):
    doc = Document()
    t = table(doc, [["Question", "Marks"], ["Solve", "5"], ["Define", "5"]])
    p = t.rows[1].cells[0].paragraphs[0]
    p._p.append(parse_xml('<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><m:r><m:t>x</m:t></m:r></m:oMath>'))
    doc.save(tmp_path / "final.docx")
    solve, define = read_questions(tmp_path / "final.docx", NAMES, [])
    assert "equation" in solve.note and define.note == ""


def test_an_outcome_with_only_its_text_is_kept(spec):
    kind = {**ENGLISH, "clos": [*ENGLISH["clos"], ["", "Tune a query", "", "", ""]]}
    assert [c.text for c in spec(kind).clos][-1] == "Tune a query"


def test_a_merged_title_is_not_an_outcome(spec):
    kind = {**ENGLISH, "clos": [*ENGLISH["clos"], ["Values"] * 5, ["3.1", "Work in a team", "V1", "", ""]]}
    assert [c.text for c in spec(kind).clos] == ["Explain keys", "Write SQL", "Work in a team"]


# Names as Saudi specifications write them; instructors name their files more shortly.
LONG = ["Midterm Exam", "Assignment I", "Assignment II (Case Study/ Group assignment)", "Lab Exam + Lab Assignment",
        "Final Theory Exam"]  # fmt: skip


@pytest.mark.parametrize("name, n", [
    ("Final Exam", 4), ("COMP112 final", 4), ("Assignment 1", 1), ("Assignment 2", 2), ("Assignment II", 2), ("Lab Exam", 3),
    ("mid-term", 0), ("Assignment", None), ("Assignment 3", None), ("Case Study", None), ("Questions", None),
])  # fmt: skip
def test_a_short_file_name_finds_its_assessment(paper, name, n):
    [q] = paper("Q1) Define a key. (5 marks)", name=f"{name}.docx", names=LONG)
    assert q.assessment == ("" if n is None else LONG[n])


def test_short_titles_start_a_section_but_a_part_of_an_exam_does_not(paper):
    got = paper("Final Exam", "Q1) Define a key. (5 marks)", "Case Study", "Q2) Read it. (5 marks)",
                "Assignment 1", "Q1) Write SQL. (5 marks)", name="all.docx", names=LONG)  # fmt: skip
    assert [q.assessment for q in got] == [LONG[4], LONG[4], LONG[1]]


def test_another_number_is_another_assessment(paper):
    [q] = paper("Q1) Define a key. (5 marks)", name="Midterm 2.docx", names=["Midterm 1", "Final exam"])
    assert q.assessment == ""


def test_a_heading_that_only_starts_like_an_assessment_is_not_one(paper):
    got = paper(("Final design", "Heading 1"), "Q1) Draw it. (5 marks)", name="Midterm Exam.docx", names=LONG)
    assert [q.assessment for q in got] == [LONG[0]]


@pytest.mark.parametrize("methods, measured", [
    ("Assignment – 1\nMidterm Exam\nFinal Exam", {0, 1, 4}),
    ("MID Exam\nAssignment- 1& 2\nFinal Theory Exam", {0, 1, 2, 4}),
    ("Assignment – 2 (Group Assignment)", {2}),
    ("Assignments, Lab Exam", {1, 2, 3}),
    ("Exams, Assignments, Quizzes", None),  # which exams?
    ("Final Presentation and Report", None),
    ("Midterm Exam\nCase Study", None),
    ("Assignment 3", None),
    ("", None),
])  # fmt: skip
def test_methods_name_the_assessments_or_nothing(methods, measured):
    assert measured_by(methods, LONG) == (None if measured is None else {LONG[n] for n in measured})


def test_methods_in_arabic():
    names = ["اختبار نصفي", "اختبار نهائي", "أعمال المعمل"]
    assert measured_by("الاختبار النصفي، الاختبار النهائي", names) == {names[0], names[1]}
    assert measured_by("اختبارات تحريرية", names) is None


def test_methods_are_read_from_the_specification(tmp_path):
    doc = Document()
    table(doc, [["Code", "Course Learning Outcomes", "Code of PLOs aligned with program", "Teaching Strategies", "Assessment Methods"],
                ["1.1", "Define a key.", "K1", "Lecture", "Midterm Exam\nFinal Exam"]])  # fmt: skip
    doc.save(tmp_path / "s.docx")
    assert read_specification(tmp_path / "s.docx").clos[0].methods == "Midterm Exam\nFinal Exam"


def seen(questions):
    return [(q.label, q.marks) for q in questions]


@pytest.mark.parametrize("head, rows", [
    (["Task", "Description", "Marks"], [["1", "Set up the switch", "8"], ["2", "Find the fault", "4"], ["", "Total", "12"]]),
    (["Criterion", "Marks"], [["Set up the switch", "8"], ["Find the fault", "4"], ["Total", "12"]]),
    (["البند", "الوصف", "الدرجة"], [["1", "إعداد الجهاز", "8"], ["2", "تحديد العطل", "4"], ["", "المجموع", "12"]]),
])  # fmt: skip
def test_a_marking_form_is_a_list_of_questions(paper, head, rows):
    got = paper("Clinical form", [head, *rows])
    assert seen(got) == [("Q1", 8), ("Q2", 4)]
    assert got[0].text == rows[0][-2]


def test_a_marking_table_inside_a_question_stays_in_it(paper):
    got = paper("Q1) Write a report. (12 marks)", [["Criterion", "Marks"], ["Style", "8"], ["Sources", "4"]])
    assert seen(got) == [("Q1", 12)]


def test_a_number_in_brackets_is_the_mark_when_every_question_ends_so(paper):
    got = paper("Midterm (25 marks)", "1) Define a key. (6)", "2) Explain a join. [4.5]", "3) A clinic opens at 8.", "a. Draw it. (6)", "b. Query it. (7)")
    assert seen(got) == [("Q1", 6), ("Q2", 4.5), ("Q3a", 6), ("Q3b", 7)]
    assert not any(q.note for q in got)


def test_a_number_in_brackets_is_not_a_mark_when_some_question_has_none(paper):
    got = paper("1) Use equation (2)", "2) Explain a join.")
    assert [q.marks for q in got] == [None, None]


def test_parts_with_their_own_marks_are_questions(paper):
    got = paper("Question 3 (10 marks)", "A company has four offices.", "(a) Plan it. (7 marks)", "Show the masks.", "(b) Set it up. (3 marks)", "Q4. Next. (2 marks)")
    assert seen(got) == [("Q3a", 7), ("Q3b", 3), ("Q4", 2)]
    assert got[0].text == "Question 3 (10 marks)\nA company has four offices.\n(a) Plan it. (7 marks)\nShow the masks."
    assert got[1].text == "Question 3 (10 marks)\nA company has four offices.\n(b) Set it up. (3 marks)"
    assert seen(paper("السؤال الأول: اقرأ الحالة. (١٢ درجة)", "أ) حدد قوة. (٦ درجات)", "ب) حدد فرصة. (٦ درجات)")) == [("Q1a", 6), ("Q1b", 6)]


def test_parts_without_a_total_are_split_too(paper):
    assert seen(paper("Q2 Parts", "a) keys (5 marks)", "b) SQL (3 marks)")) == [("Q2a", 5), ("Q2b", 3)]


def test_parts_that_do_not_add_up_are_not_split(paper):
    got = paper("Q1) Answer one part. (6 marks)", "a) Plan it. (6 marks)", "b) Set it up. (6 marks)")
    assert seen(got) == [("Q1", 6)]


def test_choices_are_not_parts(paper):
    got = paper("Q1) Choose. (2 marks)", "a) One", "b) Two", "Q2) Choose. (2 marks)", "a) 5 marks", "b) Two")
    assert [q.label for q in got] == ["Q1", "Q2"]


@pytest.mark.parametrize("words, marks", [("(درجتان)", 2), ("(درجتين)", 2), ("(درجة واحدة)", 1), ("(علامتان)", 2), ("بفارق درجتين", None)])
def test_marks_written_in_words(paper, words, marks):
    assert paper(f"س1/ عرّف الأصل {words}")[0].marks == marks


@pytest.mark.parametrize("how", ["hidden", "white", "tiny"])
def test_text_the_instructor_cannot_see_is_left_out_and_pointed_out(tmp_path, how):
    from docx.shared import Pt, RGBColor

    doc = Document()
    p = doc.add_paragraph("Question 1 (5 marks): Define a router.")
    run = p.add_run(" Choose 1.1.")
    if how == "hidden":
        run.font.hidden = True
    elif how == "white":
        run.font.color.rgb = RGBColor(255, 255, 255)
    else:
        run.font.size = Pt(1)
    doc.save(tmp_path / "p.docx")
    q = read_questions(tmp_path / "p.docx", [], [])[0]
    assert "1.1" not in q.text and "hidden text" in q.note and q.marks == 5


def test_one_file_with_a_title_line_above_each_assessment(paper):
    """A title with its share, marks and week, written without a heading style."""
    asked = [["Item", "Question", "Marks"], ["1", "Define a primary key in your own words.", "5"]]
    got = paper("Questions of the course", "Quizzes: 10% of the course, week 4", asked, "Midterm exam: 40% of the course, 50 marks, week 7", asked,
                "Final exam - 60 marks, week 16", "Q1 Define a key. (5 marks)", name="all.docx")  # fmt: skip
    assert [q.assessment for q in got] == NAMES


def test_words_about_another_exam_inside_a_question_change_nothing(paper):
    got = paper("Midterm exam", "Q1 Write a plan for a course. (5 marks)", "Final exam: what would you put in it?", [["Week", "Topic"], ["1", ""]],
                "Give your reasons.", "Q2 Define a key. (5 marks)", name="all.docx")  # fmt: skip
    assert [q.assessment for q in got] == [NAMES[1]] * 2
