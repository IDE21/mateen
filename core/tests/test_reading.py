"""Course files that do not follow the official form: other headings, lists instead of tables, other ways to number."""

from fractions import Fraction

import pytest
from docx import Document
from openpyxl import Workbook

from mateen import shapes
from mateen.intake import read_questions, read_specification
from mateen.model import Assessment, Course, InputError, Item
from mateen.roster import load_roster
from mateen.sorting import kind_of


def word(path, *blocks):
    """A text is a line, a list of rows a table."""
    doc = Document()
    for block in blocks:
        if isinstance(block, str):
            doc.add_paragraph(block)
            continue
        wide = max(map(len, block))
        table = doc.add_table(len(block), wide)
        for cells, row in zip(table.rows, block, strict=True):
            for cell, said in zip(cells.cells, row, strict=False):
                cell.text = said
        doc.add_paragraph()
    doc.save(path)
    return path


def outcomes(path, *blocks):
    return [(c.code, c.text) for c in read_specification(word(path, *blocks)).clos]


def shares(path, *blocks):
    return [(a.name, a.weight) for a in read_specification(word(path, *blocks)).assessments]


# --- Specifications


@pytest.mark.parametrize("head, value", [
    ("Course", "title"), ("Course name", "title"), ("المقرر", "title"), ("مسمى المقرر", "title"), ("Course number", "code"), ("رقم المقرر ورمزه", "code"), ("الرمز", "code"),
])  # fmt: skip
def test_the_course_is_named_in_other_ways(tmp_path, head, value):
    said = {"title": "Data Structures", "code": "Data 101"}[value]
    assert read_specification(word(tmp_path / "a.docx", f"{head}: {said}")).course[value].value == said


@pytest.mark.parametrize("line", ["Course title and code: Public Speaking (ENG 215)", "اسم المقرر ورمزه: Public Speaking - ENG 215", "Course: ENG 215 - Public Speaking", "Course name and number: Public Speaking, ENG 215"])
def test_the_name_and_the_code_in_one_place(tmp_path, line):
    course = read_specification(word(tmp_path / "a.docx", line)).course
    assert (course["title"].value, course["code"].value) == ("Public Speaking", "ENG 215")
    course = read_specification(word(tmp_path / "b.docx", [line.split(": ")])).course
    assert (course["title"].value, course["code"].value) == ("Public Speaking", "ENG 215")


def test_a_sentence_about_the_course_is_not_its_name(tmp_path):
    course = read_specification(word(tmp_path / "a.docx", "Notes on the course: bring a laptop", "Course: this course looks at how a system is built, step by step, from the first idea to the last test of it.", "Course title: Data")).course
    assert course["title"].value == "Data" and "code" not in course


def test_outcomes_without_a_column_for_the_program(tmp_path):
    rows = [["No.", "Course Learning Outcomes", "Teaching Strategies", "Assessment Methods"], ["1.1", "Explain a process", "Lectures", "Quizzes"], ["2.1", "Compare algorithms", "Labs", "Midterm"]]
    spec = read_specification(word(tmp_path / "a.docx", rows))
    assert [(c.code, c.text, c.plo, c.methods) for c in spec.clos] == [("1.1", "Explain a process", "", "Quizzes"), ("2.1", "Compare algorithms", "", "Midterm")]


@pytest.mark.parametrize("rows", [
    [["Code", "Learning Outcomes", "Aligned PLO"], ["K1", "Describe levels", "K1"], ["S1", "Write tests", "S1"], ["V1", "Report honestly", "V1"]],
    [["CLO", "Description", "PLO"], ["1.1", "Describe levels", "K1"], ["2.1", "Write tests", "S1"], ["3.1", "Report honestly", "V1"]],
    [["CLO #", "CLO statement", "PLO code", "Assessment tool"], ["CLO 1.1", "Describe levels", "K1", "Quiz"], ["CLO 2.1", "Write tests", "S1", "Lab"], ["CLO 3.1", "Report honestly", "V1", "Lab"]],
    [["Learning Outcomes", "PLO"], ["1.1 Describe levels", "K1"], ["2.1: Write tests", "S1"], ["3.1 - Report honestly", "V1"]],
    [["الرمز", "مخرجات التعلم للمقرر", "رمز مخرج البرنامج"], ["", "المعرفة والفهم", ""], ["م1", "Describe levels", "K1"], ["", "المهارات", ""], ["م1", "Write tests", "S1"], ["", "القيم", ""], ["ق1", "Report honestly", "V1"]],
])  # fmt: skip
def test_outcomes_coded_in_other_ways(tmp_path, rows):
    assert outcomes(tmp_path / "a.docx", rows) == [("1.1", "Describe levels"), ("2.1", "Write tests"), ("3.1", "Report honestly")]


def test_outcomes_and_shares_in_lines(tmp_path):
    lines = ["Course Title: Marketing", "Course Learning Outcomes", "By the end of the course the student will be able to:", "CLO1: Define the mix", "CLO2: Analyse a market", "Assessment", "Quizzes: 10%", "Midterm exam: 30%", "Final exam - 60 %"]
    spec = read_specification(word(tmp_path / "a.docx", *lines))
    assert [c.text for c in spec.clos] == ["Define the mix", "Analyse a market"]
    assert [(a.name, a.weight) for a in spec.assessments] == [("Quizzes", 10), ("Midterm exam", 30), ("Final exam", 60)]


@pytest.mark.parametrize("title", ["Intended learning outcomes:", "Intended Learning Outcomes (ILOs)", "Student Learning Outcomes", "مخرجات تعلم المقرر", "نواتج التعلم المستهدفة"])
def test_outcomes_with_points_under_other_titles(tmp_path, title):
    assert outcomes(tmp_path / "a.docx", title, "• Organise a speech", "• Use the voice", "Grading policy:", "• Speech 50%") == [("", "Organise a speech"), ("", "Use the voice")]


def test_a_sum_in_other_words_is_not_an_activity(tmp_path):
    assert shares(tmp_path / "a.docx", [["Assessment tool", "Total marks"], ["Quiz", "40"], ["Final", "60"], ["Sum", "100"]]) == [("Quiz", 40), ("Final", 60)]


def test_lines_that_do_not_make_a_hundred_are_not_shares(tmp_path):
    assert shares(tmp_path / "a.docx", "Assessment", "Attendance: 75%", "Pass mark: 60%") == []


@pytest.mark.parametrize("head", [["Assessment", "Due", "Marks"], ["Item", "Week", "Weight"], ["Evaluation", "", "Points"], ["Assessment task", "Week Due", "Proportion of Total Assessment Score"], ["نوع التقييم", "الأسبوع", "الدرجة من 100"], ["نشاط التقويم", "", "الدرجة"]])
def test_shares_under_other_headings(tmp_path, head):
    assert shares(tmp_path / "a.docx", [head, ["Quizzes", "3", "40"], ["Final", "16", "%60"], ["Total", "", "100"]]) == [("Quizzes", 40), ("Final", 60)]


def test_marks_that_do_not_make_a_hundred_are_not_shares(tmp_path):
    assert shares(tmp_path / "a.docx", [["Item", "Marks"], ["Design", "5"], ["Code", "15"]]) == []


@pytest.mark.parametrize("head", [["Week", "Content"], ["Date", "Subject"], ["الأسبوع", "المحتوى"], ["التاريخ", "الموضوع"], ["Weeks", "Lecture topics"], ["Week no.", "Topics covered"], ["Session", "Title"], ["المحاضرة", "العنوان"], ["الأسابيع", "الوحدة"]])
def test_topics_of_a_weekly_plan(tmp_path, head):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", [head, ["1", "Processes"], ["2", "Threads"]])).topics] == ["Processes", "Threads"]


def test_other_files_are_not_taken_for_a_specification(tmp_path):
    exam = word(tmp_path / "e.docx", "Midterm Exam", "Learning outcomes: 1.1, 2.1", "1. Define a process. (4 marks)", "2. Compare two algorithms. (6 marks)")
    survey = word(tmp_path / "s.docx", [["Learning outcomes", "Strongly agree", "Agree", "Disagree"], ["1.1 I can explain a process", "5", "3", "1"], ["2.1 I can compare algorithms", "4", "4", "1"]])
    assert kind_of(exam) == "paper" and kind_of(survey) != "specification"


# --- Papers


def asked(path, *blocks):
    return [(q.label, q.marks) for q in read_questions(word(path, *blocks), ["Midterm Exam", "Final Exam"], ["1.1"])]


@pytest.mark.parametrize("starts", [("Problem 1", "Problem 2"), ("Exercise 1.", "Exercise 2."), ("Task 1:", "Task 2:"), ("First Question", "Second Question"), ("المسألة الأولى", "المسألة الثانية"), ("تمرين ١", "تمرين ٢"), ("التمرين الأول", "التمرين الثاني"), ("Case 1", "Case 2"), ("#1", "#2"), ("سؤال 1", "سؤال 2"), ("الحالة الأولى", "الحالة الثانية")])
def test_questions_called_something_else(tmp_path, starts):
    assert asked(tmp_path / "a.docx", f"{starts[0]} (15 marks)", "Find the force.", f"{starts[1]} (10 marks)", "Find the speed.") == [("Q1", 15), ("Q2", 10)]


def test_a_problem_inside_a_question_is_not_another_one(tmp_path):
    assert asked(tmp_path / "a.docx", "Q1. Solve (5 marks)", "Problem 1 of the book", "Q2. Prove (5 marks)") == [("Q1", 5), ("Q2", 5)]


def test_marks_called_points_in_arabic(tmp_path):
    assert asked(tmp_path / "a.docx", "السؤال الأول: (٦ نقاط)", "ارسم 3 نقاط", "السؤال الثاني: ارسم 4 نقاط") == [("Q1", 6), ("Q2", None)]


def test_marks_of_each_line_in_words(tmp_path):
    lines = ["أولًا: ضع علامة صح أو خطأ (درجتان لكل فقرة)", "1- الشركة شخص اعتباري.", "2- العقد يحتاج إرادة واحدة.", "ثانيًا: أجب عما يأتي", "1- اشرح أركان العقد. (٨ درجات)", "2- قارن بينهما."]
    assert asked(tmp_path / "a.docx", *lines) == [("Q1", 2), ("Q2", 2), ("Q1", 8), ("Q2", None)]


# --- Class lists

IDS = ["990100017", "990100034", "990100051"]


def course():
    names = {"Quizzes": 10, "Midterm Exam": 30, "Final Exam": 60}
    made = Course.__new__(Course)
    object.__setattr__(made, "assessments", tuple(Assessment(n, n, Fraction(w)) for n, w in names.items()))
    object.__setattr__(made, "items", tuple(Item(f"{n} item", n, Fraction(w), "1.1") for n, w in names.items()))
    return made


def listed(path, *rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    return load_roster(path, course())


@pytest.mark.parametrize("heads", [
    ("Std. ID", "Student's Name"), ("Reg. No.", "Full Name (Arabic)"), ("ID No", "Name of student"), ("University ID", "Name"), ("الرقم الجامعى", "اسم الطالب رباعي"), ("رقم الطالب/ة", "اسم الطالب/ة"),
    ("الرقم الجامعي\nStudent ID", "الاسم\nName"), ("رقم القيد", "الاسم الكامل"), ("Matric No", "Name"), ("Number", "Name"),
])  # fmt: skip
def test_the_columns_of_a_list_are_headed_in_many_ways(tmp_path, heads):
    students, _ = listed(tmp_path / "a.xlsx", ["No.", *heads], *([n, i, f"Student {n}"] for n, i in enumerate(IDS, 1)))
    assert [(s.number, s.name) for s in students] == [(i, f"Student {n}") for n, i in enumerate(IDS, 1)]


def test_a_name_in_two_columns(tmp_path):
    students, _ = listed(tmp_path / "a.xlsx", ["ID", "First Name", "Last Name"], *([i, "Sara", f"Omar{n}"] for n, i in enumerate(IDS)))
    assert [s.name for s in students] == ["Sara Omar0", "Sara Omar1", "Sara Omar2"]


def test_a_serial_number_is_not_the_number_of_a_student(tmp_path):
    students, _ = listed(tmp_path / "a.xlsx", ["Number", "Name"], [1, "One"], [2, "Two"], [3, "Three"])
    assert [(s.number, s.name) for s in students] == [(None, "One"), (None, "Two"), (None, "Three")]


@pytest.mark.parametrize("head", ["Midterm (30)", "Midterm /30", "Midterm Exam out of 30", "Midterm", "Marks of midterm exam", "Midterm - 30", "Midterm Exam [Total Pts: 30 Score] |123456", "Midterm Exam [Total Pts: 30]", "Midterm Exam\nالنصفي"])
def test_totals_headed_with_what_they_are_out_of(tmp_path, head):
    students, _ = listed(tmp_path / "a.xlsx", ["ID", head], *([i, 20 + n] for n, i in enumerate(IDS)))
    assert [s.totals for s in students] == [{"Midterm Exam": 20 + n} for n in range(3)]


@pytest.mark.parametrize("head, value", [("Midterm (25)", 20), ("Final", 88), ("Final grade", 40), ("Midterm %", 20), ("نسبة Midterm", 20), ("Midterm [Total Pts: 25 Score]", 20), ("Midterm Q1", 4), ("Midterm average", 20)])
def test_another_column_is_not_taken_for_a_total(tmp_path, head, value):
    students, _ = listed(tmp_path / "a.xlsx", ["ID", head], *([i, value] for i in IDS))
    assert [s.totals for s in students] == [{}] * 3


def test_two_columns_for_one_exam_are_left_to_the_instructor(tmp_path):
    students, notes = listed(tmp_path / "a.xlsx", ["ID", "Midterm", "Midterm (30)"], *([i, 20, 21] for i in IDS))
    assert [s.totals for s in students] == [{}] * 3 and any("more than one" in n for n in notes)


def test_a_cover_is_still_not_a_list(tmp_path):
    with pytest.raises(InputError):
        listed(tmp_path / "a.xlsx", ["Course", "Data"], ["Room", "12"])


# --- Known by what stands in the columns, whatever the headings say


def test_outcomes_beside_the_codes_of_the_program(tmp_path):
    rows = [["On completion the student can", "Program outcome"], ["Explain how an image is formed", "K1"], ["Build a simple classifier", "S2"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("", "Explain how an image is formed"), ("", "Build a simple classifier")]
    rows = [["رقم المخرج", "وصف المخرج", "مخرج البرنامج", "أداة القياس"], ["1.1", "يصف بنية البروتينات", "ع2", "اختبار"], ["2.1", "يحسب نشاط الإنزيم", "م1", "معمل"]]
    assert outcomes(tmp_path / "b.docx", rows) == [("1.1", "يصف بنية البروتينات"), ("2.1", "يحسب نشاط الإنزيم")]


@pytest.mark.parametrize("rows", [
    [["Component", "Percentage"], ["Quiz", "40%"], ["Final", "60%"]],
    [["البند", "الدرجة"], ["Quiz", "٤٠"], ["Final", "٦٠"], ["الإجمالي", "١٠٠"]],
    [["What", "When", "How much"], ["Quiz", "Week 3", "40%"], ["Final", "Week 16", "60%"]],
    [["Quiz", "Final"], ["40%", "60%"]],
    [["Quiz", "Final", "Total"], ["40", "60", "100"]],
])  # fmt: skip
def test_shares_that_make_a_hundred(tmp_path, rows):
    assert shares(tmp_path / "a.docx", rows) == [("Quiz", 40), ("Final", 60)]


@pytest.mark.parametrize("rows", [
    [["Topic", "Contact hours"], ["Processes", "40"], ["Threads", "60"]],
    [["Chapter", "Page"], ["Processes", "40"], ["Threads", "60"]],
    [["Question", "Marks"], ["Define a process.", "40"], ["Define a thread.", "60"]],
    [["Course Learning Outcomes", "PLO", "Target %"], ["1.1 Define a process", "K1", "40"], ["2.1 Write a program", "S1", "60"]],
])  # fmt: skip
def test_other_numbers_that_make_a_hundred_are_not_shares(tmp_path, rows):
    assert shares(tmp_path / "a.docx", rows) == []


def test_topics_beside_a_count(tmp_path):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", [["Wk", "Topic"], ["1", "Cost concepts"], ["2-3", "Cost sheet"], ["4", "Overheads"]])).topics] == ["Cost concepts", "Cost sheet", "Overheads"]


def test_a_list_of_topics_is_not_a_list_of_outcomes(tmp_path):
    lines = ["Learning Outcomes", [["On completion the student can", "Program outcome"], ["Explain how it works", "K1"], ["Build a simple one", "S2"]], "Topics", "1. Image formation", "2. Filters", "3. Classification"]
    spec = read_specification(word(tmp_path / "a.docx", *lines))
    assert [c.text for c in spec.clos] == ["Explain how it works", "Build a simple one"] and [t.text for t in spec.topics] == ["Image formation", "Filters", "Classification"]
    spec = read_specification(word(tmp_path / "b.docx", "Learning Outcomes", [["See", "the plan"]], "Topics", "1. Image formation", "2. Filters"))
    assert spec.clos == []


def test_outcomes_under_a_numbered_title_and_their_domains(tmp_path):
    lines = ["أولًا: مخرجات التعلم", "المعرفة:", "1.1 يعرّف النظريات", "المهارات:", "2.1 يحلل موقفًا"]
    assert outcomes(tmp_path / "a.docx", *lines) == [("1.1", "يعرّف النظريات"), ("2.1", "يحلل موقفًا")]


def test_the_title_of_the_file_names_the_course(tmp_path):
    course = read_specification(word(tmp_path / "a.docx", "CS 450: Computer Vision", "Instructor: A")).course
    assert (course["title"].value, course["code"].value) == ("Computer Vision", "CS 450")


def test_any_word_that_counts_the_questions(tmp_path):
    assert asked(tmp_path / "a.docx", "النشاط الأول: 5 درجات", "اكتب فقرة.", "النشاط الثاني: 10 درجات", "ارسم.") == [("Q1", 5), ("Q2", 10)]
    assert asked(tmp_path / "b.docx", "Part 1 (10 marks)", "1. Define it.", "2. Draw it.", "Part 2 (10 marks)", "3. Prove it.") == [("Q1", None), ("Q2", None), ("Q3", None)]


def test_a_table_of_questions_with_their_numbers_and_their_text(tmp_path):
    assert asked(tmp_path / "a.docx", [["رقم السؤال", "نص السؤال", "الدرجة", "المخرج"], ["1", "عرّف الخوارزمية.", "5", "1.1"], ["2", "اكتب برنامجًا.", "10", "2.1"]]) == [("Q1", 5), ("Q2", 10)]


@pytest.mark.parametrize("head", ["Student Code", "رقم الهوية الجامعية", "الرمز"])
def test_long_numbers_that_differ_are_the_numbers_of_the_students(tmp_path, head):
    students, _ = listed(tmp_path / "a.xlsx", [head, "Name", "Mobile"], *([i, f"Student {n}", f"05512345{n}0"] for n, i in enumerate(IDS)))
    assert [s.number for s in students] == IDS


@pytest.mark.parametrize("head", ["Mobile", "رقم الجوال", "National ID", "رقم الهوية الوطنية", "السجل المدني"])
def test_other_long_numbers_are_never_taken(tmp_path, head):
    students, _ = listed(tmp_path / "a.xlsx", [head, "Name"], *([i, f"Student {n}"] for n, i in enumerate(IDS)))
    assert [s.number for s in students] == [None] * 3


@pytest.mark.parametrize("head", ["Midterm (30%)", "Midterm 30", "الاختبار Midterm ٣٠"])
def test_totals_headed_with_their_share(tmp_path, head):
    students, _ = listed(tmp_path / "a.xlsx", ["ID", head], *([i, 20] for i in IDS))
    assert [s.totals for s in students] == [{"Midterm Exam": 20}] * 3


def test_outcomes_beside_their_own_codes_under_unknown_headings(tmp_path):
    rows = [["No.", "What students will learn", "Linked to", "How we check"], ["1.1", "State the axioms of a space", "K1", "Quiz"], ["2.1", "Solve a system by elimination", "S1", "Midterm"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("1.1", "State the axioms of a space"), ("2.1", "Solve a system by elimination")]
    rows = [["المجال", "مخرجات المقرر", "الرمز", "التقييم"], ["المعرفة", "يذكر المراحل", "ع1", "اختبار"], ["المهارات", "يحلل وثيقة", "م1", "بحث"]]
    assert [(c.text, c.plo) for c in read_specification(word(tmp_path / "b.docx", rows)).clos] == [("يذكر المراحل", "ع1"), ("يحلل وثيقة", "م1")]


@pytest.mark.parametrize("rows", [
    [["No.", "Lab task to do", "Marks"], ["1.1", "Write a loop that prints", "5"], ["1.2", "Write a loop that counts", "5"]],
    [["Section", "What it covers"], ["1.1", "How a process is made"], ["1.2", "How a process is stopped"]],
])  # fmt: skip
def test_other_numbered_lines_are_not_outcomes(tmp_path, rows):
    assert outcomes(tmp_path / "a.docx", rows) == []


def test_shares_in_a_row_with_its_own_title(tmp_path):
    assert shares(tmp_path / "a.docx", [["بيان", "اختبار أول", "نهائي", "المجموع"], ["الدرجة", "40", "60", "100"]]) == [("اختبار أول", 40), ("نهائي", 60)]


@pytest.mark.parametrize("rows", [
    [["Week", "We cover"], ["1", "Vectors"], ["2", "Matrices"], ["3", "Limits"]],
    [["م", "المحور", "الساعات"], ["1", "Vectors", "3"], ["2", "Matrices", "6"], ["3", "Limits", "6"]],
    [["أسبوع", "موضوع المحاضرة"], ["1", "Vectors"], ["2", "Matrices"], ["3", "Limits"]],
])  # fmt: skip
def test_topics_beside_their_weeks_or_hours(tmp_path, rows):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", rows)).topics] == ["Vectors", "Matrices", "Limits"]


def test_topics_in_lines_of_weeks(tmp_path):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", "Week 1: Shock", "Week 2: Chest pain", "الأسبوع 3: Fever")).topics] == ["Shock", "Chest pain", "Fever"]


@pytest.mark.parametrize("rows", [[["Week", "Assignment due"], ["1", "Homework one"], ["2", "Homework two"]], [["Week", "Lab room"], ["1", "Room A"], ["1", "Room B"]], [["Name", "Office hours"], ["Dr. A", "10"], ["Dr. B", "11"]]])
def test_other_weekly_tables_are_not_topics(tmp_path, rows):
    assert read_specification(word(tmp_path / "a.docx", rows)).topics == []


@pytest.mark.parametrize("line", ["Subject: Adult Nursing (NURS 310)", "NURS 310 Adult Nursing"])
def test_the_course_in_the_first_line(tmp_path, line):
    course = read_specification(word(tmp_path / "a.docx", line, "Learning outcomes")).course
    assert (course["title"].value, course["code"].value) == ("Adult Nursing", "NURS 310")


def test_questions_with_roman_numbers(tmp_path):
    assert asked(tmp_path / "a.docx", "Exercise I (12 points)", "Derive it.", "Exercise II (8 points)", "Integrate it.") == [("Q1", 12), ("Q2", 8)]


@pytest.mark.parametrize("heads", [("Learner", "Learner ref", "Mark"), ("الطالب", "الرقم", "درجة")])
def test_a_list_is_known_by_its_numbers_and_names(tmp_path, heads):
    rows = [[f"Sara Omar{n}", i, 20] for n, i in enumerate(IDS)]
    students, _ = listed(tmp_path / "a.xlsx", ["College of Science"], ["Section 5"], heads, *rows)
    assert [(s.number, s.name) for s in students] == [(i, f"Sara Omar{n}") for n, i in enumerate(IDS)]
    assert kind_of(tmp_path / "a.xlsx") == "students"


def test_the_family_name_first_and_the_most_marks(tmp_path):
    students, _ = listed(tmp_path / "a.xlsx", ["Student ID", "Surname", "Given name", "Mid-term exam (max 30)", "Final Exam (max. 60)"], *([i, "Omar", "Sara", 20, 40] for i in IDS))
    assert [(s.name, s.totals) for s in students] == [("Sara Omar", {"Midterm Exam": 20, "Final Exam": 40})] * 3


def test_long_numbers_that_are_not_of_students(tmp_path):
    with pytest.raises(InputError):
        listed(tmp_path / "a.xlsx", ["Book", "ISBN", "Price"], *([f"A long title {n}", i, 20] for n, i in enumerate(IDS)))


def test_a_section_is_not_the_name_of_the_course(tmp_path):
    assert "title" not in read_specification(word(tmp_path / "a.docx", "CS 331 - Section 2, First 2026")).course
    assert "title" not in read_specification(word(tmp_path / "b.docx", "حسب 110 | الشعبة الأولى")).course


def test_the_title_of_a_domain_in_two_cells_is_not_an_outcome(tmp_path):
    rows = [["", "Learning outcomes", "PLO"], ["", "المعرفة والفهم", "المعرفة والفهم"], ["1.1", "Explain it", "K1"], ["", "المهارات", "المهارات"], ["2.1", "Build it", "S1"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("1.1", "Explain it"), ("2.1", "Build it")]


def test_a_table_that_repeats_its_outcomes_or_names_is_another_table(tmp_path):
    rows = [["Question", "Text of it", "Linked"], *([str(n), "Explain the main concepts of it", "K1"] for n in range(3))]
    assert outcomes(tmp_path / "a.docx", [["No.", *rows[0][1:]], *rows[1:]]) == []
    assert shares(tmp_path / "b.docx", [["Assessment", "Marks"], ["Quiz", "20"], ["Quiz", "30"], ["Final", "50"]]) == []


def test_a_code_before_the_outcome_is_not_part_of_it(tmp_path):
    rows = [["Outcomes", "Mapped PLO", "Measured through"], ["CLO1 Write a clear thesis", "S1", "Essay"], ["CLO2: Support a claim well", "S2", "Essay"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("", "Write a clear thesis"), ("", "Support a claim well")]


def test_other_words_for_the_course_the_shares_and_the_plan(tmp_path):
    spec = read_specification(word(tmp_path / "a.docx", "اسم المادة: التصميم", "رمز المادة: فنن 230", [["Assignment", "Out of"], ["Essay", "60"], ["Final", "40"]], [["الأسبوع", "المحاضرة"], ["1", "الألوان"], ["2", "الشعارات"]]))
    assert (spec.course["title"].value, spec.course["code"].value) == ("التصميم", "فنن 230")
    assert [a.weight for a in spec.assessments] == [60, 40] and [t.text for t in spec.topics] == ["الألوان", "الشعارات"]


@pytest.mark.parametrize("head", ["Name (as in system)", "اسم الطالب باللغة العربية"])
def test_names_headed_with_an_explanation(tmp_path, head):
    students, _ = listed(tmp_path / "a.xlsx", ["ID", head], *([i, "Sara Omar"] for i in IDS))
    assert [s.name for s in students] == ["Sara Omar"] * 3


def test_questions_with_their_outcomes_are_not_the_list_of_outcomes(tmp_path):
    rows = [["Item", "Learning outcome", "Code"], ["Midterm 1", "Explain it well", "K1"], ["Midterm 2", "Explain it well", "K1"], ["Final 1", "Build it well", "S1"]]
    assert outcomes(tmp_path / "a.docx", rows) == []


def test_what_mateen_made_is_not_a_specification_or_a_list(tmp_path):
    rows = [["Item", "Assessment", "Max score", "CLO", "PLO", "CLO text"], ["q1", "Quiz", "5", "1.1", "K1", "Explain it well"], ["q2", "Quiz", "5", "1.1", "K1", "Explain it well"]]
    assert outcomes(tmp_path / "a.docx", rows) == []
    book = Workbook()
    book.active.title = "Sheets"
    for row in [["University number", 1, 2, "Total"], ["Right answer", "A", "B"], ["Mark", 1, 1], *([i, "A", "B", 2] for i in IDS)]:
        book.active.append(row)
    book.save(tmp_path / "b.xlsx")
    assert kind_of(tmp_path / "b.xlsx") == "other"


# --- Second round, 2026-12-29


@pytest.mark.parametrize("marks", [("I.", "II.", "III."), ("One)", "Two)", "Three)"), ("أولًا:", "ثانيًا:", "ثالثًا:"), ("1/", "2/", "3/"), ("(1)", "(2)", "(3)"), ("i)", "ii)", "iii)"), ("١/", "٢/", "٣/")])
def test_questions_with_a_bare_number(tmp_path, marks):
    lines = [f"{m} Say what it is. ({n} marks)" for n, m in enumerate(marks, 4)]
    assert asked(tmp_path / "a.docx", *lines) == [("Q1", 4), ("Q2", 5), ("Q3", 6)]


def test_bare_numbers_without_marks_or_out_of_order_are_not_questions(tmp_path):
    for n, lines in enumerate([["(1) Be on time.", "(2) Bring a pen."], ["(2) Say it. (4 marks)", "(5) Draw it. (4 marks)"]]):
        with pytest.raises(InputError):
            asked(tmp_path / f"{n}.docx", *lines)


def test_a_table_of_questions_and_their_parts(tmp_path):
    rows = [["Question", "Part", "Text", "Marks"], ["1", "a", "Define the pH of it.", "2"], ["1", "b", "Find the pH of it.", "3"], ["2", "a", "Balance the equation here.", "5"]]
    assert asked(tmp_path / "a.docx", rows) == [("Q1a", 2), ("Q1b", 3), ("Q2a", 5)]


def test_a_cover_with_other_columns_is_still_a_cover(tmp_path):
    rows = [["Question", "Outcome", "Marks", "Student"], ["1", "1.1", "4", ""], ["2", "2.1", "6", ""]]
    assert asked(tmp_path / "a.docx", rows, "Q1. Define it.", "Q2. Draw it.") == [("Q1", 4), ("Q2", 6)]


def test_shares_under_a_name_for_several(tmp_path):
    rows = [["نوع التقييم", "التفاصيل", "الدرجة"], ["أعمال السنة", "واجبات", "40"], ["أعمال السنة", "مشروع", "20"], ["اختبارات", "نهائي", "40"]]
    assert shares(tmp_path / "a.docx", rows) == [("واجبات", 40), ("مشروع", 20), ("نهائي", 40)]


def test_shares_explained_between_brackets(tmp_path):
    assert shares(tmp_path / "a.docx", "الأعمال الفصلية: 60 درجة (اختبار نصفي 40، مشروع 20)", "الاختبار النهائي: 40 درجة") == [("اختبار نصفي", 40), ("مشروع", 20), ("الاختبار النهائي", 40)]
    assert shares(tmp_path / "b.docx", "Course work: 60% (two reports, 4 weeks)", "Final exam: 40%") == []


def test_outcomes_in_a_table_without_headings(tmp_path):
    rows = [["Knowledge and understanding", "Knowledge and understanding"], ["K1", "Name the bones"], ["K2", "Describe the heart"], ["Skills", "Skills"], ["S1", "Identify organs"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("1.1", "Name the bones"), ("1.2", "Describe the heart"), ("2.1", "Identify organs")]
    assert outcomes(tmp_path / "b.docx", [["1.1", "How a process starts"], ["1.2", "How a process stops"]]) == []


def test_outcomes_with_only_the_assessment_beside_them(tmp_path):
    rows = [["Learning Outcome", "Assessment"], ["CLO-1: Identify problems", "Case study"], ["CLO-2: Apply a theory", "Final"]]
    spec = read_specification(word(tmp_path / "a.docx", rows))
    assert [(c.text, c.methods) for c in spec.clos] == [("Identify problems", "Case study"), ("Apply a theory", "Final")]


def test_outcomes_in_lines_without_any_sign(tmp_path):
    lines = ["Course Learning Outcomes", "After completing this course students will:", "Explain the laws", "Solve problems", "Assessment", "Quizzes 40%", "Final exam 60%"]
    assert outcomes(tmp_path / "a.docx", *lines) == [("", "Explain the laws"), ("", "Solve problems")]
    assert outcomes(tmp_path / "b.docx", "Learning Outcomes", "This course is about systems.", "Dr. Salem teaches it on Sunday.", "Bring a laptop.") == []


@pytest.mark.parametrize("rows, found", [
    ([["Date", "Lecture", "Lab"], ["Week 1", "The heart", "Model"], ["Week 2", "The lungs", "Chest"]], ["The heart", "The lungs"]),
    ([["#", "Topic", "Reading"], ["1", "The heart", "Ch 1"], ["2", "The lungs", "Ch 2"]], ["The heart", "The lungs"]),
])
def test_topics_beside_other_columns(tmp_path, rows, found):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", rows)).topics] == found


def test_topics_in_lines_under_another_title(tmp_path):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", "المحاور", "1- النموذج العلائقي", "2- لغة SQL")).topics] == ["النموذج العلائقي", "لغة SQL"]


@pytest.mark.parametrize("line", ["Title: Business Ethics | Code: MGT 330 | Credits: 2", "Syllabus: Business Ethics (MGT 330)", "خطة تدريس مقرر: Business Ethics (MGT 330)", "Course code: MGT 330   Title: Business Ethics"])
def test_the_course_in_a_line_with_other_things(tmp_path, line):
    course = read_specification(word(tmp_path / "a.docx", "College of X", line)).course
    assert (course["title"].value, course["code"].value) == ("Business Ethics", "MGT 330")


@pytest.mark.parametrize("cell", ["Sara Omar - {}", "{} - Sara Omar", "Sara Omar ({})", "{}\nSara Omar"])
def test_the_name_and_the_number_in_one_cell(tmp_path, cell):
    students, _ = listed(tmp_path / "a.xlsx", ["No.", "Student name and ID", "Final Exam"], *([n, cell.format(i), 40 + n] for n, i in enumerate(IDS, 1)))
    assert [(s.number, s.name, s.totals) for s in students] == [(i, "Sara Omar", {"Final Exam": 40 + n}) for n, i in enumerate(IDS, 1)]
    assert kind_of(tmp_path / "a.xlsx") == "students"


def test_a_sheet_whose_first_domain_stands_alone(tmp_path):
    book = Workbook()
    for row in [["Course title:", "Human Anatomy"], [], ["Knowledge"], ["K1", "Name the bones"], ["K2", "Describe the heart"], ["Skills"], ["S1", "Identify organs"], [], ["Course topics"], ["Motion"], ["Forces"]]:
        book.active.append(row)
    book.save(tmp_path / "a.xlsx")
    spec = read_specification(tmp_path / "a.xlsx")
    assert [(c.code, c.text) for c in spec.clos] == [("1.1", "Name the bones"), ("1.2", "Describe the heart"), ("2.1", "Identify organs")]
    assert [t.text for t in spec.topics] == ["Motion", "Forces"]


@pytest.mark.parametrize("line", ["Course Number & Title: ENG 215 – Public Speaking", "Course code and name: ENG 215, Public Speaking", "رمز المقرر واسمه: ENG 215 - Public Speaking"])
def test_the_code_before_the_name(tmp_path, line):
    course = read_specification(word(tmp_path / "a.docx", line)).course
    assert (course["title"].value, course["code"].value) == ("Public Speaking", "ENG 215")


def test_a_code_label_beside_the_name(tmp_path):
    assert read_specification(word(tmp_path / "a.docx", [["Course name:", "Digital Logic", "Code:", "CEN 220"]])).course["code"].value == "CEN 220"
    assert read_specification(word(tmp_path / "b.docx", "اسم المقرر: الإسعافات", "رمزه: صحة 105")).course["code"].value == "صحة 105"
    assert "code" not in read_specification(word(tmp_path / "c.docx", [["Outcome", "Text", "Code:", "K1"]])).course


def test_shares_after_a_line_of_dots(tmp_path):
    assert shares(tmp_path / "a.docx", "Homework .......... 40%", "Final ____ 60%") == [("Homework", 40), ("Final", 60)]


def test_numbered_outcomes_beside_the_way_of_measuring(tmp_path):
    rows = [["نواتج التعلم المتوقعة", "طريقة القياس"], ["1. يتعرف على العلامات", "اختبار"], ["2. يطبق الإنعاش", "اختبار عملي"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("", "يتعرف على العلامات"), ("", "يطبق الإنعاش")]


def test_weeks_counted_in_words(tmp_path):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", "الأسبوع الأول: الإغماء", "الأسبوع الثاني: الإنعاش", "الأسبوع الثالث: الحروق")).topics] == ["الإغماء", "الإنعاش", "الحروق"]


def test_parts_with_a_stroke_and_first_questions(tmp_path):
    assert asked(tmp_path / "a.docx", "س1: أجب عما يلي:", "أ/ ما هو الربا؟ (3 درجات)", "ب/ ما هو الغرر؟ (3 درجات)", "س2: اذكر الأركان. (4 درجات)") == [("Q1a", 3), ("Q1b", 3), ("Q2", 4)]
    assert asked(tmp_path / "b.docx", "1st Question (6 marks)", "Define it.", "2nd Question (9 marks)", "Compare.") == [("Q1", 6), ("Q2", 9)]


def test_a_numbered_title_ends_the_outcomes(tmp_path):
    lines = ["1. Course Learning Outcomes", "1.1 Explain how a lens works", "2.1 Measure a wave", "2. Assessment", "Lab = 40%", "Final = 60%", "3. Topics", "Reflection", "Lenses"]
    spec = read_specification(word(tmp_path / "a.docx", *lines))
    assert [c.text for c in spec.clos] == ["Explain how a lens works", "Measure a wave"]
    assert [a.weight for a in spec.assessments] == [40, 60] and [t.text for t in spec.topics] == ["Reflection", "Lenses"]
    assert outcomes(tmp_path / "b.docx", "Learning Outcomes", "1. Explain it", "2. Measure it", "3. Grading policy") == [("", "Explain it"), ("", "Measure it")]


def test_labels_with_a_stroke_and_a_code_beside_the_name(tmp_path):
    course = read_specification(word(tmp_path / "a.docx", "المقرر/ الرياضيات المتقطعة", "رمز المقرر/ ريض 251")).course
    assert (course["title"].value, course["code"].value) == ("الرياضيات المتقطعة", "ريض 251")
    assert read_specification(word(tmp_path / "b.docx", [["اسم المقرر", "مهارات", "الرمز", "نجم 101"]])).course["code"].value == "نجم 101"


def test_more_titles_of_topics(tmp_path):
    rows = [["Lecture #", "Lecture title", "Date"], ["1", "Copying", "Jan 5"], ["2", "Editing", "Jan 12"]]
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", rows)).topics] == ["Copying", "Editing"]
    assert [t.text for t in read_specification(word(tmp_path / "b.docx", "الموضوعات الرئيسية:", "1- المجموعات", "2- العلاقات")).topics] == ["المجموعات", "العلاقات"]


def test_a_table_for_each_question(tmp_path):
    one, two = [["السؤال الأول", "5 درجات"], ["عرّف الاستثمار.", ""]], [["السؤال الثاني", "10 درجات"], ["قارن بين السهم والسند.", ""]]
    assert asked(tmp_path / "a.docx", one, two) == [("Q1", 5), ("Q2", 10)]


def test_tasks_with_letters(tmp_path):
    assert asked(tmp_path / "a.docx", "Task A (10 marks)", "Write it.", "Task B (15 marks)", "Sort it.") == [("Q1", 10), ("Q2", 15)]


def test_one_mark_for_each_statement_in_words(tmp_path):
    lines = ["السؤال الأول: ضع علامة صح أو خطأ — لكل عبارة درجة واحدة", "1. الأرض كروية.", "2. القمر نجم.", "3. الشمس كوكب.", "السؤال الثاني: علّل. (7 درجات)"]
    assert asked(tmp_path / "a.docx", *lines) == [("Q1", 3), ("Q2", 7)]


def test_given_names_and_a_total_of_quizzes(tmp_path):
    students, _ = listed(tmp_path / "a.xlsx", ["Student Number", "Family Name", "Given Names", "Quizzes total", "Final total"], *([i, "Omar", "Sara", 7, 50] for i in IDS))
    assert [(s.name, s.totals) for s in students] == [("Sara Omar", {"Quizzes": 7})] * 3


@pytest.mark.parametrize("user", ["u{}", "stu-{}", "{}s", "KSU {}"])
def test_a_user_name_is_not_a_name_and_a_number(tmp_path, user):
    rows = [["Omar", "Sara", user.format(i), i, 20 + n] for n, i in enumerate(IDS, 1)]
    students, _ = listed(tmp_path / "a.xlsx", ["Last name", "First name", "Username", "Student ID", "Midterm Exam"], *rows)
    assert [(s.number, s.name) for s in students] == [(i, "Sara Omar") for i in IDS]


def test_a_list_with_its_own_columns_is_not_pulled_apart(tmp_path):
    rows = [[f"Sara Omar - {i}", i, "Sara Omar", 20 + n] for n, i in enumerate(IDS, 1)]
    students, _ = listed(tmp_path / "a.xlsx", ["Label", "Student ID", "Student name", "Midterm Exam"], *rows)
    assert [(s.number, s.name) for s in students] == [(i, "Sara Omar") for i in IDS]


def test_shares_in_one_line(tmp_path):
    assert shares(tmp_path / "a.docx", "تقويم الطلاب: بحث 20٪، مشاركة 10٪، اختبار نصفي 30٪، اختبار نهائي 40٪") == [("بحث", 20), ("مشاركة", 10), ("اختبار نصفي", 30), ("اختبار نهائي", 40)]
    assert shares(tmp_path / "b.docx", "Grading: quizzes 20%, midterm 30% and final 50%.") == [("quizzes", 20), ("midterm", 30), ("final", 50)]
    assert shares(tmp_path / "c.docx", "Of the class, boys 40%, girls 60%") == []


def test_outcomes_with_their_domain_beside_them(tmp_path):
    rows = [["م", "مخرج التعلم", "المجال"], ["1", "يعدد أسباب الهجرة", "معرفة"], ["2", "يحلل وثيقة", "مهارات"]]
    assert outcomes(tmp_path / "a.docx", rows) == [("", "يعدد أسباب الهجرة"), ("", "يحلل وثيقة")]
    assert outcomes(tmp_path / "b.docx", [["#", "Learning outcome", "Note"], ["1", "Explain it", "Sunday"], ["2", "Measure it", "Monday"]]) == []


def test_a_phone_beside_the_name_is_not_the_number_of_the_student(tmp_path):
    phones = ["0550100017", "0550100034", "0550100051"]
    book = Workbook()
    for row in [["م", "اسم الطالب ورقم الجوال", "Midterm Exam"], *([n, f"سارة عمر {p}", 20 + n] for n, p in enumerate(phones, 1))]:
        book.active.append(row)
    book.save(tmp_path / "a.xlsx")
    with pytest.raises(InputError):
        load_roster(tmp_path / "a.xlsx", course())
    book.active["B1"] = "الطالب"
    book.save(tmp_path / "b.xlsx")
    with pytest.raises(InputError):
        load_roster(tmp_path / "b.xlsx", course())


def test_a_title_of_outcomes_that_goes_on(tmp_path):
    assert outcomes(tmp_path / "a.docx", "Learning Outcomes: students who pass this course can", "1. Identify the parts", "2. Apply the remedies") == [("", "Identify the parts"), ("", "Apply the remedies")]


def test_objectives_only_where_no_outcomes_are_listed(tmp_path):
    goals = ["Objectives", "- Describe the water cycle", "- Measure air quality"]
    assert outcomes(tmp_path / "a.docx", *goals) == [("", "Describe the water cycle"), ("", "Measure air quality")]
    assert outcomes(tmp_path / "b.docx", *goals, "Learning Outcomes", "- Explain rain", "- Sample water") == [("", "Explain rain"), ("", "Sample water")]


def test_the_code_and_the_name_after_the_word_course(tmp_path):
    course = read_specification(word(tmp_path / "a.docx", "Course: ENV 101 Environmental Science")).course
    assert (course["title"].value, course["code"].value) == ("Environmental Science", "ENV 101")


def test_a_bare_name_above_a_code(tmp_path):
    course = read_specification(word(tmp_path / "a.docx", [["الاسم", "الكيمياء العضوية"], ["الرمز والرقم", "كيم 240"]])).course
    assert (course["title"].value, course["code"].value) == ("الكيمياء العضوية", "كيم 240")
    assert "title" not in read_specification(word(tmp_path / "b.docx", [["الاسم", "سارة عمر"], ["الرقم الجامعي", IDS[0]]])).course


def test_units_with_their_titles(tmp_path):
    rows = [["رقم الوحدة", "عنوان الوحدة"], ["1", "الهيدروكربونات"], ["2", "الكحولات"]]
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", rows)).topics] == ["الهيدروكربونات", "الكحولات"]


def test_lines_with_shares_are_not_outcomes(tmp_path):
    lines = ["Objectives", "Describe the water cycle", "Measure air quality"]
    for n, title in enumerate(["Evaluation scheme", "How you are marked"]):
        found = outcomes(tmp_path / f"{n}.docx", *lines, title, "Participation (40%)", "Final (60%)", "Schedule", "Week 1 - Rain", "Week 2 - Air")
        assert found == [("", "Describe the water cycle"), ("", "Measure air quality")]


# --- Plans whose headings say nothing that is known: read by what stands in them (`shapes.py`)

WEEKS = [["When", "We look at"], ["Week 1", "Maps"], ["Week 2", "Rivers"]]
PARTS = [["Quiz", "20"], ["Project", "30"], ["Final", "50"]]


@pytest.mark.parametrize("blocks", [
    (["Goals you will reach:", "- Read a map", "- Measure a river"], WEEKS),
    ([[["Benchmark", "Seen in"], ["Read a map", "Quiz"], ["Measure a river", "Project"]]], WEEKS),
    ([[["Skill outcomes"], ["Read a map"], ["Value outcomes"], ["Measure a river"]]], WEEKS),
    (["By June you should be able to (1) read a map, and (2) measure a river."], WEEKS),
])  # fmt: skip
def test_outcomes_by_their_verbs(tmp_path, blocks):
    found = [t.lower() for _, t in outcomes(tmp_path / "a.docx", *blocks[0], blocks[1])]
    assert found == ["read a map", "measure a river"]


def test_arabic_outcomes_by_their_verbs(tmp_path):
    assert outcomes(tmp_path / "a.docx", "ماذا سيتعلم الطالب", "يرسم خريطة", "يقيس نهرًا", PARTS) == [("", "يرسم خريطة"), ("", "يقيس نهرًا")]


@pytest.mark.parametrize("block", [PARTS, [["", "Quiz", "Project", "Final"], ["Worth", "20%", "30%", "50%"]], "Result = Quiz 20% + Project 30% + Final 50%"])
def test_shares_by_their_sum(tmp_path, block):
    assert shares(tmp_path / "a.docx", block, WEEKS) == [("Quiz", 20), ("Project", 30), ("Final", 50)]


@pytest.mark.parametrize("blocks", [[WEEKS], [[["الأسبوع الأول", "Maps"], ["الأسبوع الثاني", "Rivers"]]], ["Session 1. Maps", "Session 2. Rivers"], ["What we cover", "- Maps", "- Rivers"]])
def test_topics_by_their_order(tmp_path, blocks):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", *blocks, PARTS)).topics] == ["Maps", "Rivers"]


@pytest.mark.parametrize("blocks", [["GEO 204 | Physical Geography | 3 credits"], [[["Course", "GEO 204"], ["Name", "Physical Geography"]]], [[["Name:", "Physical Geography", "Number:", "GEO 204"]]]])
def test_the_course_by_its_code(tmp_path, blocks):
    course = read_specification(word(tmp_path / "a.docx", *blocks, PARTS, WEEKS)).course
    assert (course["title"].value, course["code"].value) == ("Physical Geography", "GEO 204")


def test_one_shape_alone_is_no_course_plan(tmp_path):
    found = read_specification(word(tmp_path / "a.docx", "Things to do", "- Read the rules", "- Write your name", "- Answer two questions"))
    assert not found.clos and not found.assessments and not found.topics
    assert not read_specification(word(tmp_path / "b.docx", PARTS)).assessments


def test_a_paper_stays_a_paper(tmp_path):
    path = word(tmp_path / "a.docx", "Final exam", "1. Define a map. (20 marks)", "2. Draw a river. (30 marks)", "3. Compare two lakes. (50 marks)", [["Question", "Marks"], ["1", "20"], ["2", "30"], ["3", "50"]])
    assert kind_of(path) == "paper"


def test_names_with_numbers_are_not_outcomes(tmp_path):
    rows = [["Student", "Section"], ["Test Student 01", "A"], ["Test Student 02", "A"], ["Test Student 03", "B"]]
    assert not outcomes(tmp_path / "a.docx", rows, PARTS, WEEKS)


def test_the_pages_of_a_table_of_contents_are_not_topics(tmp_path):
    for n, lines in enumerate((["Contents", "Student Results 3", "Grade Distribution 3", "Recommendations 4"], ["Contents", "Student Results......3", "Grade Distribution......3"])):
        assert not read_specification(word(tmp_path / f"{n}.docx", *lines, [["Course outcome", "Program outcome"], ["Read a map", "K1"], ["Draw a map", "S1"]], PARTS)).topics


def test_a_report_of_a_course_is_not_read_by_shape(tmp_path):
    path = word(tmp_path / "a.docx", "Course report", [["Outcome", "Target"], ["Read a map", "80%"], ["Draw a map", "80%"]], WEEKS)
    assert not read_specification(path).clos and kind_of(path) != "specification"


def test_numbers_without_a_space_and_signs_alone(tmp_path):
    assert outcomes(tmp_path / "a.docx", "قادرًا على أن:", "1.يسجل القيود", "2.يعد الميزان", "-- ..", PARTS) == [("", "يسجل القيود"), ("", "يعد الميزان")]


def test_goals_that_are_counted_are_not_weeks(tmp_path):
    rows = [["Goal", "Students will", "Measured with"], ["Goal 1", "Define a map", "Quiz"], ["Goal 2", "Draw a river", "Final"]]
    spec = read_specification(word(tmp_path / "a.docx", rows, PARTS, WEEKS))
    assert [c.text for c in spec.clos] == ["Define a map", "Draw a river"] and [t.text for t in spec.topics] == ["Maps", "Rivers"]


def test_counted_lines_under_a_title_and_topics_after_a_colon(tmp_path):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", "Plan of lectures", "Lecture 1. Maps", "Lecture 2. Rivers", PARTS)).topics] == ["Maps", "Rivers"]
    assert [t.text for t in read_specification(word(tmp_path / "b.docx", "المواضيع: الخرائط، الأنهار، البحيرات", PARTS)).topics] == ["الخرائط", "الأنهار", "البحيرات"]


def test_tables_of_one_sheet_are_told_apart(tmp_path):
    book = Workbook()
    for row in ([["Skill", "Indicator"], ["Reading", "Read a map"], ["Drawing", "Draw a river"], [], *PARTS, [], ["Module", "Content"], [1, "Maps"], [2, "Rivers"]]):
        book.active.append(row)
    book.save(tmp_path / "a.xlsx")
    spec = read_specification(tmp_path / "a.xlsx")
    assert [c.text for c in spec.clos] == ["Read a map", "Draw a river"] and len(spec.assessments) == 3 and [t.text for t in spec.topics] == ["Maps", "Rivers"]


def test_the_sentence_above_the_outcomes_is_not_one(tmp_path):
    rows = [["يتوقع من الطالب بعد المقرر أن"], ["يحلل خريطة"], ["يضبط بوصلة"]]
    assert [t for _, t in outcomes(tmp_path / "a.docx", rows, PARTS)] == ["يحلل خريطة", "يضبط بوصلة"]


def test_a_title_that_names_the_course(tmp_path):
    assert read_specification(word(tmp_path / "a.docx", "وصف مقرر: التسويق الرقمي", PARTS, WEEKS)).course["title"].value == "التسويق الرقمي"


@pytest.mark.parametrize("blocks, found", [
    (["On finishing, students can", "- Predict a flood", "- Report a result with care", "Class rules", "- Switch off your phone"], ["Predict a flood", "Report a result with care"]),
    (["The student who completes this course:", "- Places a river on a map", "- Weighs two sources"], ["Places a river on a map", "Weighs two sources"]),
    (["يهدف المقرر إلى تمكين الطالب من:", "- صياغة سؤال بحثي", "- اختيار عينة مناسبة"], ["صياغة سؤال بحثي", "اختيار عينة مناسبة"]),
    ([[["المهارة المستهدفة", "الشاهد"], ["تصبغ شريحة بصبغة", "اختبار"], ["تعزل مستعمرة من عينة", "تقرير"]]], ["تصبغ شريحة بصبغة", "تعزل مستعمرة من عينة"]),
    (["Learners will be able to", [["LO1", "Size a panel for a home"], ["LO2", "Advise a client on cost"]]], ["Size a panel for a home", "Advise a client on cost"]),
    ([[["Outcome", "PI"], ["O1. Compute a sum", "a1"], ["O2. Sketch a curve", "b2"]]], ["Compute a sum", "Sketch a curve"]),
    (["Course syllabus", "Knowledge outcomes", "Explain a river", "Skill outcomes", "Draw a map", "Write a report"], ["Explain a river", "Draw a map", "Write a report"]),
    ([[["Outcome", "Seen in"], ["يحلل جدارًا ناريًا", "Quiz"], ["يضبط جدارًا ناريًا", "Final"]]], ["يحلل جدارًا ناريًا", "يضبط جدارًا ناريًا"]),
])  # fmt: skip
def test_outcomes_after_a_sentence_or_a_heading_that_promises_them(tmp_path, blocks, found):
    assert [t for _, t in outcomes(tmp_path / "a.docx", *blocks, PARTS, WEEKS)] == found


def test_what_the_student_must_bring_is_no_outcome(tmp_path):
    assert not outcomes(tmp_path / "a.docx", "Students must bring:", "- A laptop with a charger", "- A scientific calculator", PARTS, WEEKS)


def test_topics_beside_a_date_and_sessions_with_letters(tmp_path):
    rows = [["Class", "Date", "Subject matter"], ["1", "5 Sep", "Maps"], ["2", "12 Sep", "Rivers"]]
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", rows, PARTS)).topics] == ["Maps", "Rivers"]
    assert [t.text for t in read_specification(word(tmp_path / "b.docx", "Session A: Maps", "Session B: Rivers", PARTS)).topics] == ["Maps", "Rivers"]


@pytest.mark.parametrize("blocks", [
    [[["Subject code", "GEO 204", "Subject title", "Physical Geography"]]], [[["Module", "Physical Geography"], ["Module code", "GEO 204"]]],
    ["دليل الطالب لمقرر Physical Geography (GEO 204)"], ["خطة مقرر Physical Geography", "الرمز: GEO 204"],
])  # fmt: skip
def test_the_course_under_more_labels(tmp_path, blocks):
    course = read_specification(word(tmp_path / "a.docx", *blocks, PARTS, WEEKS)).course
    assert (course["title"].value, course["code"].value) == ("Physical Geography", "GEO 204")


def test_a_table_of_modules_does_not_name_the_course(tmp_path):
    assert "title" not in read_specification(word(tmp_path / "a.docx", [["Module", "Content"], ["1", "Maps"], ["2", "Rivers"]], PARTS)).course


@pytest.mark.parametrize("lines, found", [
    (["Skills you will gain", "- Recognise a flood", "- Argue a case"], ["Recognise a flood", "Argue a case"]),
    (["Students will show the ability to:", "a) classify a rock", "b) recommend a dam"], ["classify a rock", "recommend a dam"]),
    (["نتوقع منك في نهاية الفصل أن", "- تكتب الحروف بالنسخ", "- تنفذ لوحة خطية"], ["تكتب الحروف بالنسخ", "تنفذ لوحة خطية"]),
    (["يصبح الطالب قادرًا على:", "قراءة تقرير قصير", "كتابة رسالة إحالة"], ["قراءة تقرير قصير", "كتابة رسالة إحالة"]),
])  # fmt: skip
def test_outcomes_after_more_sentences(tmp_path, lines, found):
    assert [t for _, t in outcomes(tmp_path / "a.docx", *lines, PARTS, WEEKS)] == found


@pytest.mark.parametrize("rows", [
    [["Dates", "Theme"], ["Sep 3 - Sep 7", "Maps"], ["Sep 10 - Sep 14", "Rivers"]], [["Week of", "We will do"], ["Jan 4", "Maps"], ["Jan 11", "Rivers"]],
    [["الوحدة", "العنوان", "الصفحات"], ["الأولى", "Maps", "1-20"], ["الثانية", "Rivers", "21-40"]],
])  # fmt: skip
def test_topics_beside_dates_and_units_in_words(tmp_path, rows):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", rows, PARTS)).topics] == ["Maps", "Rivers"]


@pytest.mark.parametrize("blocks", [
    [[["GEO 204", "Physical Geography", "Fall 2026"]]], ["Physical Geography", "GEO 204, 2 credits, Section 04"], ["اسم المادة ورمزها: Physical Geography، GEO 204"],
    [[["المادة", "Physical Geography"], ["رمزها", "GEO 204"]]], ["Welcome to GEO 204: Physical Geography"],
])  # fmt: skip
def test_the_course_beside_its_code(tmp_path, blocks):
    course = read_specification(word(tmp_path / "a.docx", *blocks, PARTS)).course
    assert (course["title"].value, course["code"].value) == ("Physical Geography", "GEO 204")


def test_the_first_activity_is_not_a_heading(tmp_path):
    rows = [["Graded item", "Goals", "Share of final mark"], ["Lab tasks", "G1", "30%"], ["Project", "G2", "30%"], ["Written exam", "G2", "40%"]]
    assert shares(tmp_path / "a.docx", rows, WEEKS) == [("Lab tasks", 30), ("Project", 30), ("Written exam", 40)]
    assert shares(tmp_path / "b.docx", [["Work", "Marks available"], ["Notebook", "40"], ["Lab exam", "60"], ["All", "100"]], WEEKS) == [("Notebook", 40), ("Lab exam", 60)]


@pytest.mark.parametrize("blocks, title, code", [
    (["Physical Geography", "Course number GEO 204", PARTS], "Physical Geography", "GEO 204"),
    (["توصيف مقرر دراسي", "الجغرافيا الطبيعية 2 - جغر 204", PARTS], "الجغرافيا الطبيعية 2", "جغر 204"),
    ([[["Course Code and Title", "GEO 204 Physical Geography"]], PARTS, [["No.", "Subject", "Hours"], ["1", "Maps", "2"], ["2", "Rivers", "3"]]], "Physical Geography", "GEO 204"),
])  # fmt: skip
def test_a_heading_is_never_the_name_of_the_course(tmp_path, blocks, title, code):
    course = read_specification(word(tmp_path / "a.docx", *blocks)).course
    assert (course["title"].value, course["code"].value) == (title, code)


def test_a_number_before_its_letters_is_not_taken_for_a_code(tmp_path):
    assert "code" not in read_specification(word(tmp_path / "a.docx", "مقرر رقم 214 ريض: الجبر الخطي", PARTS, WEEKS)).course


def test_shares_joined_by_and(tmp_path):
    assert shares(tmp_path / "a.docx", "واجبات (٢٠٪) ومشروع (٣٠٪) واختبار نهائي (٥٠٪)", WEEKS) == [("واجبات", 20), ("مشروع", 30), ("اختبار نهائي", 50)]
    assert shares(tmp_path / "b.docx", "Quiz (20%), project (30%) and final (50%)", WEEKS) == [("Quiz", 20), ("project", 30), ("final", 50)]


def test_a_stroke_after_the_number_of_a_topic(tmp_path):
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", "مواضيع المقرر مرتبة:", "1/ الخرائط", "2/ الأنهار", PARTS)).topics] == ["الخرائط", "الأنهار"]


def test_the_shares_after_the_outcomes_are_not_one_of_them(tmp_path):
    lines = ["تمكين الطالب من:", "1- صياغة سؤال بحثي", "2- اختيار عينة مناسبة", "3- تفصيل الدرجات: عرض 40%، تقرير 60%"]
    assert [t for _, t in outcomes(tmp_path / "a.docx", *lines, WEEKS)] == ["صياغة سؤال بحثي", "اختيار عينة مناسبة"]


def test_the_heading_that_promises_outcomes_is_not_one_and_a_topic_may_look_like_a_verb(tmp_path):
    rows = [["م", "بعد دراسة المقرر يستطيع الطالب أن"], ["1", "يرسم خريطة لمدينة"], ["2", "يقيس عمق نهر"]]
    spec = read_specification(word(tmp_path / "a.docx", rows, PARTS, [["Module", "Content"], ["1", "Research questions"], ["2", "Survey analysis"]]))
    assert [c.text for c in spec.clos] == ["يرسم خريطة لمدينة", "يقيس عمق نهر"] and [t.text for t in spec.topics] == ["Research questions", "Survey analysis"]


def test_an_unknown_verb_between_two_known_ones(tmp_path):
    lines = ["On finishing, students can", "Predict a flood", "Titrate a weak acid", "Report a result with care", "How you will be marked"]
    assert [t for _, t in outcomes(tmp_path / "a.docx", *lines, PARTS, WEEKS)] == lines[1:4]


# --- A table of outcomes with only the code and the outcome. 1.1 has the form of a date too.


@pytest.mark.parametrize("codes", [("1.1", "2.1", "3.1"), ("1.1", "1.2", "2.1"), ("1-1", "1-2", "3-1")])
@pytest.mark.parametrize("head, texts", [
    (("Code", "Course Learning Outcome"), ("Describe the zones of the ocean", "Identify common reef fish", "Respect protected areas")),
    (("CLO", "Description"), ("Describe the zones of the ocean", "Identify common reef fish", "Respect protected areas")),
    (("الرمز", "مخرجات التعلم"), ("يشرح مبدأ التوزيع العشوائي", "يحلل نتائج تجربة بعاملين", "يلتزم بأمانة تسجيل البيانات")),
])  # fmt: skip
def test_a_table_of_codes_and_outcomes_is_not_a_table_of_dates(codes, head, texts):
    rows = [list(head), *map(list, zip(codes, texts, strict=True))]
    assert [(c.code, c.text) for c in shapes._outcome_column(rows, "x")] == [(c.replace("-", "."), t) for c, t in zip(codes, texts, strict=True)]
    assert shapes._topic_column(rows, "x") == []


@pytest.mark.parametrize("head, days", [(("Date", "Topic"), ("1.9", "3.9", "8.9")), (("Date", "Topic"), ("1.9", "2.9", "3.9")), (("Section", "Topic"), ("1.1", "1.2", "2.1"))])
def test_topics_beside_dates_or_sections_are_still_topics(head, days):
    rows = [list(head), *map(list, zip(days, ("Ocean zones", "Coral reefs", "Tides and currents"), strict=True))]
    assert [t.text for t in shapes._topic_column(rows, "x")] == ["Ocean zones", "Coral reefs", "Tides and currents"]
    assert shapes._outcome_column(rows, "x") == []


# --- What the first run of the benchmark left unread, in other words


@pytest.mark.parametrize("line, rows", [
    ("محتوى المقرر", [["الأول", "نشأة المدن"], ["الثاني", "تخطيط الأحياء"], ["الثالث", "النقل العام"]]),
    ("What we cover", [["1", "Early cities"], ["2", "Street plans"], ["3", "Public transport"]]),
])  # fmt: skip
def test_numbered_topics_without_headings_under_a_line_that_names_them(tmp_path, line, rows):
    lines = ["CLOs", "1. Describe the growth of cities", "2. Draw a street plan"]
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", *lines, PARTS, line, rows)).topics] == [r[1] for r in rows]
    other = read_specification(word(tmp_path / "b.docx", *lines, PARTS, "Committee members", rows))
    assert other.topics == []


@pytest.mark.parametrize("rows", [
    [["Knowledge", "State the laws of motion"], ["", "Explain friction"], ["Skills", "Fit a line to data"], ["Values", "Own up to an error in a reading"]],
    [["المعرفة", "يذكر قوانين الحركة"], ["المهارات", "يرسم منحنى من قراءات"], ["القيم", "أمانة تسجيل القراءات كما هي"]],
])  # fmt: skip
def test_the_domain_beside_each_outcome_and_no_heading(tmp_path, rows):
    assert [t for _, t in outcomes(tmp_path / "a.docx", rows, PARTS, WEEKS)] == [r[1] for r in rows]


def test_the_ways_to_teach_beside_each_domain_are_not_outcomes(tmp_path):
    ways = [["Knowledge", "Lectures and short discussions in class"], ["Skills", "Laboratory work in small groups"], ["Values", "Group projects with peer feedback"]]
    assert outcomes(tmp_path / "a.docx", ways, PARTS, WEEKS) == []
    assert outcomes(tmp_path / "b.docx", [["Domain", "Teaching strategies"], ["Knowledge", "Explain with worked examples"], ["Skills", "Practise in the laboratory"]], PARTS, WEEKS) == []


@pytest.mark.parametrize("head", ["Module no.", "Module #", "Unit no"])
def test_the_name_of_a_module_beside_its_number(tmp_path, head):
    course = read_specification(word(tmp_path / "a.docx", [[head.split()[0], "Soil Mechanics"], [head, "CIV 341"]], PARTS, WEEKS)).course
    assert (course["title"].value, course["code"].value) == ("Soil Mechanics", "CIV 341")


def test_outcomes_counted_in_words(tmp_path):
    lines = ["يُتوقع من الطالب في نهاية المقرر:", "أولًا: أن يصف طبقات التربة", "ثانياً - أن يحسب الإجهاد", "ثالثا: يكتب تقريرًا فنيًا"]
    assert [t for _, t in outcomes(tmp_path / "a.docx", *lines, PARTS, WEEKS)] == ["يصف طبقات التربة", "يحسب الإجهاد", "يكتب تقريرًا فنيًا"]
    lines = ["Students will be able to:", "First, describe the layers of soil", "Second: compute the stress"]
    assert [t for _, t in outcomes(tmp_path / "b.docx", *lines, PARTS, WEEKS)] == ["describe the layers of soil", "compute the stress"]


@pytest.mark.parametrize("line, rows", [
    ("What we cover", [["1", "40 contact hours"], ["2", "80 study hours"]]),
    ("Course content and reading", [["1", "Campbell Biology"], ["2", "Molecular Biology of the Cell"]]),
    ("محتوى المقرر ومراجعه", [["1", "أساسيات الأحياء"], ["2", "علم الخلية"]]),
])  # fmt: skip
def test_numbered_hours_and_books_are_not_topics(tmp_path, line, rows):
    lines = ["CLOs", "1. Describe the growth of cities", "2. Draw a street plan"]
    assert read_specification(word(tmp_path / "a.docx", *lines, PARTS, line, rows)).topics == []


def test_the_table_of_lectures_is_named_above_it(tmp_path):
    lines = ["CLOs", "1. Describe the growth of cities", "2. Draw a street plan"]
    rows = [["الأول", "الخلية"], ["الثاني", "الأنسجة"], ["الثالث", "الأعضاء"]]
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", *lines, PARTS, "جدول المحاضرات", rows)).topics] == ["الخلية", "الأنسجة", "الأعضاء"]


def test_topics_counted_in_words(tmp_path):
    lines = ["CLOs", "1. Describe the growth of cities", "2. Draw a street plan"]
    assert [t.text for t in read_specification(word(tmp_path / "a.docx", *lines, PARTS, "موضوعات المقرر:", "أولًا: الخلية النباتية", "ثانيًا: الأنسجة الحيوانية")).topics] == ["الخلية النباتية", "الأنسجة الحيوانية"]
