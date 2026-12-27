"""What the answers say about the questions. The students are invented."""

from fractions import Fraction

from openpyxl import load_workbook

from mateen.analysis import FEW, SURE, analyse
from mateen.bubbles import Form
from mateen.sheets import Paper, Sheets


def group(size: int, questions: int = 10) -> list[list[int]]:
    """The key is all 0. The better the student, the more is right: student n knows the questions up to his level."""
    return [[0 if q * size < (n + 1) * questions else 1 + (n + q) % 3 for q in range(questions)] for n in range(size)]


ONES = [Fraction(1)] * 10


def one(papers, question, key=None, marks=ONES):
    return analyse(papers, key or [0] * 10, marks, 4)["questions"][question]


def test_nothing_is_said_of_a_few_sheets():
    assert analyse(group(FEW - 1), [0] * 10, ONES, 4) == {"papers": FEW - 1, "enough": False, "sure": False, "average": "", "total": "10", "questions": []}


def test_how_many_were_right_and_what_the_others_chose():
    papers = [[0], [0], [0], [2], [-1]] * 4
    found = analyse(papers, [0], [Fraction(2)], 4)
    assert found["average"] == "1.2" and found["total"] == "2"
    q = found["questions"][0]
    assert (q["n"], q["right"], q["share"], q["counts"], q["empty"]) == (1, 0, 60, [12, 0, 4, 0], 4)


def test_a_question_that_all_know_or_nearly_nobody_knows():
    papers = group(40)
    assert "easy" in one([[0, *p[1:]] for p in papers], 0)["flags"]
    assert "hard" in one(papers, 9)["flags"] and "hard" not in one(papers, 4)["flags"]


def test_a_wrong_key_is_suspected():
    """The good students agree on an option that the key calls wrong."""
    key = [0] * 10
    key[4] = 1
    q = one(group(40), 4, key)
    assert q["flags"][0] == "key" and q["instead"] == 0


def test_a_question_that_the_weak_know_better_than_the_good():
    assert "against" not in one(group(40), 5)["flags"]
    turned = [[*p[:5], 0 if n < 20 else 1, *p[6:]] for n, p in enumerate(group(40))]
    assert "against" in one(turned, 5)["flags"]


def test_a_small_group_gets_no_word_on_telling_apart():
    papers = [[*p[:5], 0 if n < 20 else 1, *p[6:]] for n, p in enumerate(group(SURE - 1))]
    found = analyse(papers, [0] * 10, ONES, 4)
    assert found["enough"] and not found["sure"]
    assert all(q["apart"] is None and "against" not in q["flags"] for q in found["questions"])


def test_the_same_answer_from_all_has_nothing_to_compare():
    q = one([[0] * 10] * 40, 0)
    assert q["apart"] is None and q["flags"] == ["easy"]


def sitting(folder, papers, key) -> Sheets:
    sheets = Sheets()
    sheets.form, sheets.key, sheets.marks = Form(10, 4), list(key), list(ONES)
    sheets.papers = [Paper(n, folder / f"{n}.png", state="approved", number=str(441000000 + n), answers=a) for n, a in enumerate(papers, 1)]
    return sheets


def test_only_approved_sheets_count_and_no_student_is_named(tmp_path):
    sheets = sitting(tmp_path, group(12), [0] * 10)
    sheets.papers[0].state = "read"
    found = sheets.status()["analysis"]
    assert found["papers"] == 11 and "4410000" not in str(found)
    sheets.key[0] = None
    assert sheets.status()["analysis"] is None


def test_the_file_of_the_marks_has_the_questions_too(tmp_path):
    key = [0] * 10
    key[4] = 1
    sheets = sitting(tmp_path, group(40), key)
    assert sheets.set_mark("2") == ""
    book = load_workbook(sheets.saved)
    assert book.active.title == "Sheets"
    ws = book["Questions"]
    assert [c.value for c in ws[1]] == ["Question", "Right answer", "Right (%)", "أ", "ب", "ج", "د", "Empty", "Look at"]
    assert ws["A6"].value == 5 and ws["D6"].value == '=COUNTIF(Sheets!$F$4:$F$43,D$1)' and "right answer" in ws["I6"].value
    assert ws["C6"].value == "=ROUND(100*COUNTIF(Sheets!$F$4:$F$43,B6)/40,0)"
    assert not any("4410000" in str(c.value) for row in ws for c in row)


def test_the_file_of_a_few_sheets_says_nothing_of_the_questions(tmp_path):
    sheets = sitting(tmp_path, group(FEW - 1), [0] * 10)
    sheets.set_mark("2")
    assert load_workbook(sheets.saved).sheetnames == ["Sheets"]


def test_a_corrected_key_changes_what_is_said(tmp_path):
    key = [0] * 10
    key[4] = 1
    sheets = sitting(tmp_path, group(40), key)
    assert "key" in sheets.status()["analysis"]["questions"][4]["flags"]
    assert sheets.set_key(5, 0) == ""
    assert "key" not in sheets.status()["analysis"]["questions"][4]["flags"]


def test_a_question_that_all_guess_does_not_accuse_the_key():
    """One more chose another option, and whoever chose it is hardly better than the others."""
    turn = [0, 2, 1, 3, 1]
    papers = [[*p[:9], turn[n % 5]] for n, p in enumerate(group(40))]
    q = one(papers, 9)
    assert q["counts"][q["instead"]] > q["counts"][0] and "key" not in q["flags"]


def test_a_suspected_key_is_said_once():
    key = [0] * 10
    key[4] = 1
    assert one(group(40), 4, key)["flags"] == ["key"]
