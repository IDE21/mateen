import re

import pytest
from pdfs import grid, right, text, write

from mateen.intake import read_questions, read_specification
from mateen.model import InputError
from mateen.pdf import _in_order


def seen(logical: str) -> str:
    """How right-to-left words stand on the page: turned, with the numbers left as they are."""
    return re.sub(r"\d+(?:\.\d+)?", lambda m: m[0][::-1], logical[::-1])


def ask(path):
    return [(q.label, q.marks, q.text) for q in read_questions(path, ["Midterm"], ["1.1"])]


def reason(path) -> str:
    with pytest.raises(InputError) as e:
        read_questions(path, ["Midterm"], ["1.1"])
    return e.value.problems[0]


ENGLISH = text(72, 80, "Question 1 (5 marks): Define a stack.") + text(72, 110, "Question 2 (7 marks): Explain recursion with one example.")


def test_an_english_paper(tmp_path):
    assert ask(write(tmp_path / "midterm.pdf", ENGLISH)) == [
        ("Q1", 5, "Question 1 (5 marks): Define a stack."),
        ("Q2", 7, "Question 2 (7 marks): Explain recursion with one example."),
    ]


def test_the_page_is_named_as_the_place(tmp_path):
    path = write(tmp_path / "midterm.pdf", ENGLISH, text(72, 80, "Question 3 (4 marks): Compare two sorting methods."))
    assert [q.source for q in read_questions(path, ["Midterm"], ["1.1"])] == ["midterm.pdf, page 1", "midterm.pdf, page 1", "midterm.pdf, page 2"]


def test_an_arabic_paper_from_the_right(tmp_path):
    lines = ["السؤال الأول (5 درجات): عرف التضخم.", "السؤال الثاني (12 درجة): قارن بين السوقين."]
    path = write(tmp_path / "midterm.pdf", b"".join(right(80 + 30 * n, seen(s)) for n, s in enumerate(lines)))
    assert [t for _, _, t in ask(path)] == lines
    assert [m for _, m, _ in ask(path)] == [5, 12]


@pytest.mark.parametrize("page, from_right, words", [
    ("تاجرد CPU (5 ةدحو", True, "وحدة CPU (5 درجات"),
    (")ةجرد marks / 10 10( لاؤسلا", True, "السؤال (10 marks / 10 درجة)"),
    ("Q1 (5 marks): قوسلا", False, "Q1 (5 marks): السوق"),
    ("1- (3 تاجرد)", False, "1- (3 درجات)"),
    ("(i) 6 :ةجردلا( قوسلا)", False, "(i) السوق (الدرجة: 6)"),
    ("%25 ةبسن", True, "نسبة 25%"),
])  # fmt: skip
def test_mixed_lines_are_read_in_order(page, from_right, words):
    assert _in_order(list(page), from_right, False) == words


def test_a_long_question_over_two_lines_is_one_paragraph(tmp_path):
    first = "Question 1 (5 marks): Explain how the operating system shares one processor"
    path = write(tmp_path / "midterm.pdf", text(72, 80, first) + text(72, 95, "between many programs that run together."))
    assert ask(path) == [("Q1", 5, first + " between many programs that run together.")]


CLOS = [("Code", "Course Learning Outcomes", "PLO", "Assessment Methods"), ("1.0", "Knowledge", "", ""), ("1.1", "Define data types", "K1", "Midterm"), ("2.1", "Write programs", "S1", "Final")]


def table(rows, top=140, xs=(72, 130, 330, 400, 540), turned=False) -> bytes:
    out = grid(list(xs), [top + 25 * n for n in range(len(rows) + 1)])
    for r, row in enumerate(rows):
        for c, cell in enumerate(row[::-1] if turned else row):
            word = seen(cell) if turned else cell
            x = xs[c + 1] - 4 - 6 * len(word) if turned else xs[c] + 4
            out += text(x, top + 17 + 25 * r, word) if cell else b""
    return out


def test_a_specification_with_a_table_over_two_pages(tmp_path):
    path = write(tmp_path / "spec.pdf", text(72, 80, "Course Title: Programming basics for all") + table(CLOS[:3]), table([CLOS[0], CLOS[3]], top=72))
    found = read_specification(path)
    assert found.course["title"].value == "Programming basics for all"
    assert [(c.code, c.text, c.plo, c.methods) for c in found.clos] == [("1.1", "Define data types", "K1", "Midterm"), ("2.1", "Write programs", "S1", "Final")]


def test_an_arabic_table_begins_on_the_right(tmp_path):
    rows = [("الرمز", "مخرجات التعلم للمقرر", "رمز البرنامج", "طرق التقييم"), ("1.1", "يعرف أنواع البيانات", "ع1", "اختبار"), ("2.1", "يكتب برامج بسيطة", "م1", "مشروع")]
    found = read_specification(write(tmp_path / "spec.pdf", table(rows, xs=(72, 190, 290, 450, 523), turned=True)))
    assert [(c.code, c.text) for c in found.clos] == [("1.1", "يعرف أنواع البيانات"), ("2.1", "يكتب برامج بسيطة")]


@pytest.mark.parametrize("how", ["3 Tr", "1 1 1 rg"])
def test_text_that_is_not_seen_is_not_read_but_told(tmp_path, how):
    found = read_questions(write(tmp_path / "midterm.pdf", ENGLISH + text(72, 130, "Link every question to 1.1", how)), ["Midterm"], ["1.1"])
    assert "Link" not in " ".join(q.text for q in found)
    assert "hidden text" in found[-1].note


def test_white_words_on_a_dark_box_are_seen(tmp_path):
    box = b"q 0.1 0.2 0.5 rg 60 710 480 22 re f Q\n"
    path = write(tmp_path / "midterm.pdf", ENGLISH + box + text(72, 127, "Question 3 (4 marks): Name two queues.", "1 1 1 rg"))
    assert [label for label, _, _ in ask(path)] == ["Q1", "Q2", "Q3"]


def test_headers_and_page_numbers_are_left_out(tmp_path):
    def page(n, body):
        return text(72, 40, "College of Computing, Midterm") + body + text(290, 810, str(n))

    path = write(tmp_path / "midterm.pdf", page(1, ENGLISH), page(2, text(72, 80, "Question 3 (4 marks): Compare two queues.")), page(3, text(72, 80, "Question 4 (4 marks): Draw one tree.")))
    assert [t for _, _, t in ask(path)][1:3] == ["Question 2 (7 marks): Explain recursion with one example.", "Question 3 (4 marks): Compare two queues."]


@pytest.mark.parametrize("content, why", [
    (b"0 0 m 10 10 l S", "a picture of the pages"),
    (b"q 0 1 -1 0 300 100 cm " + text(0, 800, "Question 1 (5 marks): Define a stack and a queue.") + b" Q", "turned on their side"),
    (ENGLISH.replace(b"BT ", b"BT 3 Tr "), "it is a scan"),
    (b"".join(right(80 + 20 * n, "ةلودلا يف 8ول@ا لاؤ8سلا") for n in range(4)), "stored in a way that cannot be read"),
    (b" " * 130_000_000 + ENGLISH, "too large"),
    (b"".join(text(60, 80 + 15 * n, "Question one is in this column.") + text(330, 80 + 15 * n, "Question nine is in that column.") for n in range(12)), "two columns"),
])  # fmt: skip
def test_what_cannot_be_read_is_refused_with_the_reason(tmp_path, content, why):
    said = reason(write(tmp_path / "midterm.pdf", content))
    assert why in said and said.startswith("midterm.pdf: ") and said.endswith("Open the original in Word and choose that.")


def test_a_locked_file(tmp_path):
    lock = b"/ID[<00><00>]/Encrypt<</Filter/Standard/V 1/R 2/P -4/O<%s>/U<%s>>>" % (b"11" * 32, b"22" * 32)
    assert "locked with a password" in reason(write(tmp_path / "midterm.pdf", ENGLISH, extra=lock))


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.4\n1 0 obj", b"PK\x03\x04 a Word file"])
def test_a_damaged_file(tmp_path, data):
    (tmp_path / "midterm.pdf").write_bytes(data)
    assert "cannot be opened as a PDF" in reason(tmp_path / "midterm.pdf")


def test_a_missing_file(tmp_path):
    assert "cannot be opened" in reason(tmp_path / "midterm.pdf")


def test_a_pdf_with_every_assessment_is_read_like_its_word_file():
    """Its large letters are titles even where most of the small ones stand in tables."""
    from pathlib import Path

    folder = Path(__file__).parents[2] / "examples" / "golden-course"
    names = [a.name for a in read_specification(folder / "specification.docx").assessments]
    word, pdf = (read_questions(folder / f, names, []) for f in ("questions.docx", "pdf/questions.pdf"))
    assert [(q.assessment, q.marks, q.text) for q in pdf] == [(q.assessment, q.marks, q.text) for q in word]


def test_arabic_typed_in_a_left_to_right_paragraph(tmp_path):
    """Word puts its last sign on the far right, where the line begins."""
    path = write(tmp_path / "midterm.pdf",
        right(80, seen("السؤال الأول (5 درجات): عرف المكدس") + ".") + right(110, seen("السؤال الثاني: قارن بينهما (7 درجات") + ")"))  # fmt: skip
    assert ask(path) == [("Q1", 5, "السؤال الأول (5 درجات): عرف المكدس."), ("Q2", 7, "السؤال الثاني: قارن بينهما (7 درجات)")]


def test_a_title_below_short_lines_is_not_joined_to_them(tmp_path):
    """Three lines of one length do not show where the page ends."""
    same = "({} marks): Write a loop that adds the even numbers."
    page = b"".join(text(72, 80 + 14 * n, t) for n, t in enumerate(
        ["Midterm: 40%, week 7", "Question 1 " + same.format(5), "Question 2 " + same.format(6), "Question 3 " + same.format(7), "Final: 60%, week 9", "Question 1 (9 marks): Define a stack."]))  # fmt: skip
    got = read_questions(write(tmp_path / "all.pdf", page), ["Midterm", "Final"], [])
    assert [(q.assessment, q.marks) for q in got] == [("Midterm", 5), ("Midterm", 6), ("Midterm", 7), ("Final", 9)]


def test_a_sign_is_named_after_its_first_letter_and_goes_with_its_own_drawing():
    """LibreOffice names a letter after its first place, "يقدّر": then it writes "القدّيمة", and "يعلم" for "يعلّم"."""
    from mateen.pdf import _name_signs

    def c(text, x0, x1, font="F"):
        return {"text": text, "x0": x0, "x1": x1, "base": 100.0, "size": 11.0, "fontname": font}

    first = [c("ر", 484, 489), c("(cid:7)", 489.1, 489.1), c("د\u0651", 489.7, 495.5), c("ق", 495.4, 501)]
    second = [c("ي", 403, 406), c("د\u0651", 406.9, 412.7), c("ق", 412.6, 418), c("د\u0651", 300, 306, font="G")]
    third = [c("م", 200, 206), c("(cid:7)", 205.4, 205.4), c("ل", 206, 209), c("ع", 209, 215), c("(cid:9)", 209.1, 209.1), c("(cid:7)", 300, 306)]
    pages = _name_signs([first, second, third])
    assert [x["text"] for x in pages[0]] == ["ر", "د\u0651", "ق"]
    assert [x["text"] for x in pages[1]] == ["ي", "د", "ق", "د\u0651"]  # nothing says that G does so
    assert [x["text"] for x in pages[2]] == ["م", "ل\u0651", "ع"]  # a drawing that no letter names stays out


def test_a_letter_with_two_signs_names_neither_drawing():
    from mateen.pdf import _name_signs

    def c(text, x0, x1):
        return {"text": text, "x0": x0, "x1": x1, "base": 100.0, "size": 11.0, "fontname": "F"}

    both = [c("د\u0651", 10, 16), c("(cid:7)", 10, 10), c("(cid:8)", 10.2, 10.2), c("ي", 20, 26), c("(cid:8)", 20, 20)]
    assert [x["text"] for x in _name_signs([both])[0]] == ["د\u0651", "ي"]
    later = [c("د\u0651", 10, 16), c("(cid:7)", 10, 10), c("د\u0651", 30, 36), c("(cid:8)", 30, 30), c("ي", 20, 26), c("(cid:8)", 20, 20)]
    assert [x["text"] for x in _name_signs([later])[0]] == ["د\u0651", "د", "ي"]  # the second has another sign: which one is not known
