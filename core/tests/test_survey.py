"""The student survey: counted without a name, a number or a comment in what is written. All data are invented."""

# ruff: noqa: F811

import datetime

import pytest
from docx import Document
from pdfs import grid, text, write
from test_bubbles import folder, pictures  # noqa: F401
from test_check import GOLDEN
from test_office import book, word
from test_transfer import app  # noqa: F401

from mateen.inputs import load_course, load_grades
from mateen.model import InputError
from mateen.sorting import kind_of
from mateen.survey import TooFew, read_survey, summary

SECRETS = ("Sara Example", "سارة مثال", "sara@example.edu", "441200111", "0555555555", "The doctor knows Sara")
EN = ("Strongly agree", "Agree", "Neutral", "Disagree", "Strongly disagree")
AR = ("أوافق بشدة", "أوافق", "محايد", "لا أوافق", "لا أوافق بشدة")


def answers(*rows, heads=("The course was clear", "The exams were fair")):
    """What a form gives: who and when, then the answers, then a comment."""
    out = [["Timestamp", "Email address", "Student name", "الرقم الجامعي", "Mobile", *heads, "Any comments?"]]
    for n, row in enumerate(rows):
        out.append([datetime.datetime(2026, 12, 1, 9, n), "sara@example.edu", "Sara Example", 441200111 + n, "0555555555", *row, ["The doctor knows Sara", "More examples", None, "no"][n % 4]])
    return out


AGREED = [(EN[0], EN[1]), (EN[0], EN[1]), (EN[1], EN[3]), (EN[2], EN[3]), (EN[1], None), (EN[0], EN[4])]


def clean(survey, text):
    assert not any(s in text or s in str([l.text for l in survey.lines]) for s in SECRETS)
    return text


def test_answers_in_words(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", Answers=answers(*AGREED)))
    assert (s.people, s.scale, s.asks) == (6, 5, False)
    assert clean(s, summary(s)) == "\n".join([
        "Student survey: 6 students answered.",
        "Average of the questions: 3.47 of 5.",
        "1. The course was clear: 4.33 of 5, 83.3% agree.",
        "2. The exams were fair: 2.60 of 5, 40.0% agree (5 answers).",
    ])


def test_arabic_answers_give_arabic(tmp_path):
    rows = [(AR[0],), (AR[1],), (AR[1] + " ",), ("محايدة",), ("غير موافق بشدة",)]
    s = read_survey(book(tmp_path / "s.xlsx", ردود=[["طابع زمني", "الاسم الثلاثي", "شرح الأستاذ واضح"], *[[datetime.datetime(2026, 12, 1), "سارة مثال", *r] for r in rows]]))
    assert clean(s, summary(s)).split("\n") == ["استبيان الطلاب: عدد من جاوبوا 5.", "1. شرح الأستاذ واضح: 3.40 من 5، نسبة الموافقين 60.0%."]


def test_words_without_their_strong_forms_give_only_the_share(tmp_path):
    """Agree, neutral, disagree may be a scale of three: an average of five would be a guess."""
    s = read_survey(book(tmp_path / "s.xlsx", S=answers(*[(EN[1], EN[2])] * 5)))
    assert "1. The course was clear: 100.0% agree." in summary(s) and "of 5" not in summary(s)


@pytest.mark.parametrize(("words", "line"), [
    (["ممتاز", "جيد جدًا", "جيد", "مقبول", "ضعيف"], "3.00 من 5، نسبة ممتاز وجيد جدًا 40.0%"),
    (["نعم", "نعم", "نعم", "لا", "إلى حد ما"], "نسبة نعم 60.0%"),
    (["دائمًا", "غالبًا", "أحيانًا", "نادرًا", "أبدًا"], "3.00 من 5، نسبة دائمًا وغالبًا 40.0%"),
    (["راضية جدًا", "راض", "محايد", "غير راض", "لا ينطبق"], "3.50 من 5، نسبة الراضين 50.0% (عدد الإجابات 4)"),
    (["5 - أوافق بشدة", "4 - أوافق", "3 - محايد", "2 - لا أوافق", "1 - لا أوافق بشدة"], "3.00 من 5، نسبة الموافقين 40.0%"),
])  # fmt: skip
def test_other_words(tmp_path, words, line):
    s = read_survey(book(tmp_path / "s.xlsx", S=[["مناسبة المعمل", "وضوح الشرح"], *[[w, "أوافق"] for w in words]]))
    if "عدد الإجابات" in line:
        assert "1. مناسبة المعمل: أقل من 5 إجابات، فلا تُذكر نتيجتها." in summary(s)
    else:
        assert f"1. مناسبة المعمل: {line}." in summary(s)


def test_numbers_need_their_scale(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", S=answers((4, 3), (4, 2), (3, 4), (4, 1), (4, "٤"))))
    assert s.asks and s.scale is None  # four may be the best of four, or of five
    with pytest.raises(ValueError):
        summary(s)
    assert "1. The course was clear: 3.80 of 5." in summary(s, 5) and "2. The exams were fair: 2.80 of 4." in summary(s, 4)
    assert "1. The course was clear: 2.20 of 5." in summary(s, 5, turned=True)
    with pytest.raises(ValueError):
        summary(s, 3)  # an answer is above it


def test_a_five_shows_the_scale_but_the_instructor_still_says_it(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", S=answers(*[(5, 4)] * 5)))
    assert s.asks and s.scale == 5


def test_other_numbers_are_not_answers(tmp_path):
    rows = [["م", "الشعبة", "المعدل التراكمي", "وضوح الشرح", "عدالة التقييم"], *[[n, 1, 4.5, 5, 4] for n in range(1, 7)]]
    assert [x.text for x in read_survey(book(tmp_path / "s.xlsx", S=rows)).lines] == ["وضوح الشرح", "عدالة التقييم"]


def test_only_the_questions_the_instructor_keeps(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", S=answers(*AGREED)))
    assert summary(s, picked=[1]).split("\n")[1:] == ["1. The exams were fair: 2.60 of 5, 40.0% agree (5 answers)."]
    with pytest.raises(ValueError):
        summary(s, picked=[])


def test_a_grid_of_a_form_and_numbered_questions(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", S=answers(*AGREED, heads=("Rate the course [Clear goals]", "Q2. Fair exams"))))
    assert [x.text for x in s.lines] == ["Clear goals", "Fair exams"]


def test_few_answers_could_name_a_student(tmp_path):
    with pytest.raises(TooFew):
        read_survey(book(tmp_path / "s.xlsx", S=answers(*AGREED[:4])))


def test_comments_are_apart_and_in_no_order_of_the_students(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", S=answers(*AGREED)))
    assert s.comments == ("More examples", "More examples", "The doctor knows Sara", "The doctor knows Sara")


@pytest.mark.parametrize("end", ["docx", "pdf"])
def test_word_and_pdf_give_the_same(tmp_path, end):
    rows = [["The course was clear", "The exams were fair"], *[[a or "", b or ""] for a, b in AGREED]]
    if end == "docx":
        path = word(tmp_path / "s.docx", rows)
    else:
        xs, ys = [60, 300, 520], [60 + 24 * n for n in range(len(rows) + 1)]
        said = [text(xs[c] + 6, ys[n] + 16, cell, size=10) for n, row in enumerate(rows) for c, cell in enumerate(row) if cell]
        path = tmp_path / "s.pdf"
        write(path, grid(xs, ys) + b"".join(said))
    assert summary(read_survey(path)) == summary(read_survey(book(tmp_path / "s.xlsx", S=rows)))


def test_the_next_page_of_a_word_list_is_counted(tmp_path):
    rows = [["The course was clear", "The exams were fair"], *[list(r) for r in AGREED if r[1]]]
    path = word(tmp_path / "s.docx", rows, rows[1:])
    assert read_survey(path).people == 10


# --- A summary that the university made


MEANS = [["م", "العبارة", "المتوسط الحسابي", "الانحراف المعياري"], [1, "وضوح أهداف المقرر", 4.35, 0.5], [2, "عدالة التقييم", 3.9, 0.7], [3, "توفر المراجع", 4.1, 0.6], ["", "المتوسط العام", 4.12, ""]]


def test_averages_are_taken_as_they_are_written(tmp_path):
    s = read_survey(book(tmp_path / "s.xlsx", S=MEANS))
    assert s.people is None and s.asks
    assert summary(s, 5).split("\n") == ["استبيان الطلاب:", "متوسط العبارات: 4.12 من 5.", "1. وضوح أهداف المقرر: 4.35 من 5.", "2. عدالة التقييم: 3.90 من 5.", "3. توفر المراجع: 4.10 من 5."]


def test_averages_in_percent(tmp_path):
    rows = [["Statement", "Average"], ["Clear goals", "87%"], ["Fair exams", "78.5%"], ["Good labs", "90%"]]
    s = read_survey(word(tmp_path / "s.docx", rows))
    assert not s.asks and "2. Fair exams: 78.5%." in summary(s)


def test_another_file_is_refused(tmp_path):
    for n, rows in enumerate(([["Item", "Cost"], ["Paper", 50], ["Ink", 70], ["Pens", 90]], [["Name"], ["Sara Example"]])):
        with pytest.raises(InputError) as e:
            read_survey(book(tmp_path / f"{n}.xlsx", S=rows))
        assert not any(s in str(e.value) for s in SECRETS)


# --- Which file is this


def test_a_survey_is_known_among_the_files(tmp_path):
    numbers = answers(*[(5, 4)] * 6)
    assert kind_of(book(tmp_path / "a.xlsx", S=answers(*AGREED))) == "survey"
    assert kind_of(book(tmp_path / "b.xlsx", S=numbers)) == "survey"
    assert kind_of(word(tmp_path / "c.docx", [["The course was clear", "The exams were fair"], *[[a or "", b or ""] for a, b in AGREED]])) == "survey"
    assert kind_of(word(tmp_path / "d.docx", [[str(c) for c in r] for r in MEANS], before="استبيان تقييم المقرر")) == "survey"


def test_a_list_of_marks_is_not_a_survey(tmp_path):
    rows = [["Student ID", "Q1", "Q2"], *[[441200111 + n, 4, 5] for n in range(6)]]
    assert kind_of(book(tmp_path / "a.xlsx", S=rows)) == "students"


# --- In the window


def take(app, path):
    app._ask = lambda kind: str(path)
    return app.survey_take()


def test_the_page_sees_the_summary_then_saves_it(app, folder):
    seen = take(app, book(folder / "s.xlsx", S=answers(*AGREED)))
    assert (seen["why"], seen["people"], seen["scale"], seen["asks"]) == ("", 6, 5, False)
    assert seen["lines"] == ["The course was clear", "The exams were fair"] and len(seen["comments"]) == 4
    told = app.survey_text(5, False, [0, 1])
    assert told["why"] == "" and told["text"].startswith("Student survey: 6 students")
    app.change("course", 0, "student_evaluation", told["text"])
    assert app.review()["course"]["student_evaluation"]["value"] == told["text"]
    assert load_course(app._files["course"]).report.student_evaluation == told["text"]


def test_the_page_is_told_why_not(app, folder):
    assert take(app, book(folder / "a.xlsx", S=answers(*AGREED[:3])))["why"] == "few"
    assert take(app, book(folder / "b.xlsx", S=[["Item", "Cost"], ["Paper", 50]]))["why"] == "file"
    assert app.survey_text(5, False, [0])["why"] == "file"
    app._ask = lambda kind: None
    assert app.survey_take()["why"] == "cancelled"
    take(app, book(folder / "c.xlsx", S=answers(*[(4, 3)] * 5)))
    assert app.survey_text(None, False, [0])["why"] == "scale" and app.survey_text(3, False, [0])["why"] == "scale"
    assert app.survey_text(5, False, [])["why"] == "none" and app.survey_text(5, False, [9])["why"] == "none"


def test_a_survey_among_the_course_files_waits_for_the_check(app, folder):
    path = book(folder / "s.xlsx", S=answers(*AGREED))
    app._take([path])
    assert app.status()["survey"] == "s.xlsx" and not app.status()["notes"]
    app._ask = lambda kind: pytest.fail("it is here already")
    assert app.survey_take(True)["people"] == 6
    app.restart()
    assert app.status()["survey"] == "" and app.survey_text(5, False, [0])["why"] == "file"


def test_the_outputs_hold_no_student_of_the_survey(app, folder):
    from mateen.report import write_report
    from mateen.assessment import evaluate
    take(app, book(folder / "s.xlsx", S=answers(*AGREED)))
    app.change("course", 0, "student_evaluation", app.survey_text(5, False, [0, 1])["text"])
    course = load_course(app._files["course"])
    write_report(folder / "r.docx", course, evaluate(course, load_grades(GOLDEN / "grades.xlsx", course)[0]))
    said = "\n".join(p.text for p in Document(folder / "r.docx").paragraphs)
    assert "83.3% agree" in said and not any(s in said for s in SECRETS)
