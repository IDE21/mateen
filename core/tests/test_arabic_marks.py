"""The grade file in Arabic, and what Mateen says it found in it before the work begins."""

import pytest
from conftest import GOLDEN_ROWS
from openpyxl import Workbook, load_workbook

from mateen.app import App
from mateen.audit import write_audit
from mateen.assessment import evaluate
from mateen.cli import main
from mateen.inputs import load_course, load_grades
from mateen.look import look
from mateen.model import InputError
from mateen.roster import load_roster
from mateen.sorting import _book_kind
from mateen.template import write_template

HEADS = ["رمز الطالب", "الحالة", "m1", "m2", "f1", "f2"]
ARABIC = [["S1", None, 20, 20, 30, 30], ["S2", "نشط", 16, 10, 24, 15], ["S3", None, 15, 20, 24, 30], ["S4", None, "غائب", 20, 30, 30],
          ["S5", "منتظم", "معذورة", 20, 24, 30], ["S6", "منسحب", None, None, None, None]]  # fmt: skip


@pytest.fixture
def course(files):
    return load_course(files.course)


@pytest.fixture
def listed(files, course, tmp_path):
    files.write_grades([["4401", "سارة", 40, 55], ["4402", "Omar", 30, 50]], ["الرقم الجامعي", "الاسم", "Midterm exam", "Final exam"], "كشف")
    students, _ = load_roster(files.grades, course)
    write_template(tmp_path / "ar.xlsx", course, students, arabic=True)
    return tmp_path / "ar.xlsx"


def fill(path, marks):
    wb = load_workbook(path)
    ws = wb.worksheets[0]
    at = {c.value: c.column for c in ws[1]}
    for row, one in enumerate(marks, 2):
        for head, value in one.items():
            ws.cell(row, at[head]).value = value
    wb.save(path)


def test_the_same_marks_in_arabic_words_are_the_same(files, course):
    files.write_grades(GOLDEN_ROWS)
    english, _ = load_grades(files.grades, course)
    files.write_grades(ARABIC, HEADS, "درجات متين")
    assert load_grades(files.grades, course)[0] == english


def test_the_arabic_file_is_arabic_and_reads_back(listed, course):
    wb = load_workbook(listed)
    ws = wb.worksheets[0]
    assert wb.sheetnames == ["درجات متين", "الشرح"] and all(s.sheet_view.rightToLeft for s in wb)
    assert [c.value for c in ws[1]] == ["رمز الطالب", "الرقم الجامعي", "الاسم", "الحالة", "m1", "m2", "مجموع mid", "f1", "f2", "مجموع final"]
    said = " ".join(str(v) for r in wb["الشرح"].iter_rows(values_only=True) for v in r if v)
    assert all(c.alignment.readingOrder == 2 for c in wb["الشرح"]["A"][1:7])
    assert "غائب" in said and "absent" not in said and "student_key" not in said
    fill(listed, [{"m1": 20, "m2": 20, "f1": 25, "f2": 30}, {"m1": 15, "m2": 15, "f1": 25, "f2": 25}])
    assert len(load_grades(listed, course)[0]) == 2
    fill(listed, [{"m1": 19}])
    with pytest.raises(InputError, match="the marks add up to 39 but the total says 40"):
        load_grades(listed, course)


def test_excel_takes_the_words_of_both_languages(listed, recalc):
    ws = load_workbook(listed).worksheets[0]
    rules = {str(r.sqref).split(":")[0]: r for r in ws.data_validations.dataValidation}
    rule = next(r for k, r in rules.items() if k.startswith("E"))
    assert "غائب" in rule.prompt and len(rule.prompt) < 255 and len(rule.promptTitle) <= 32 and len(rule.formula1) < 255
    assert next(r for k, r in rules.items() if k.startswith("D")).formula1 == '"نشط,منسحب,محروم,مستمر,غير مكتمل"'
    wb = Workbook()
    for n, v in enumerate(["غائب", "معذورة", "absent", 20, 21, "كلام", "لم يختر"], 2):
        wb.active[f"E{n}"], wb.active[f"F{n}"] = v, "=" + rule.formula1.replace("E2", f"E{n}")
    wb.save(listed.parent / "rule.xlsx")
    assert [c.value for c in recalc(listed.parent / "rule.xlsx").active["F"][1:]] == [True, True, True, True, False, False, False]


def test_every_state_of_the_list_is_read(files, course):
    for word, state in {"نشط": "active", "منسحب": "withdrawn", "محروم": "denied", "مستمر": "in progress", "غير مكتمل": "incomplete"}.items():
        files.write_grades([["S1", word, 1, 1, 1, 1]], HEADS, "درجات متين")
        assert load_grades(files.grades, course)[0][0].status == state


def test_a_sheet_of_the_instructor_is_not_taken_for_ours(files):
    files.write_grades([["4401", 40, 55]], ["الرقم الجامعي", "Midterm exam", "Final exam"], "الدرجات")
    assert _book_kind(files.grades) != "grades"
    files.write_grades(ARABIC, HEADS, "درجات متين")
    assert _book_kind(files.grades) == "grades"


def test_a_heading_twice_in_two_languages_is_refused(files, course):
    files.write_grades([["S1", "S1", None, 1, 1, 1, 1]], ["student_key", *HEADS], "درجات متين")
    with pytest.raises(InputError, match="more than once"):
        load_grades(files.grades, course)


def test_the_audit_names_the_arabic_sheet(files, course, tmp_path):
    files.write_grades(ARABIC, HEADS, "درجات متين")
    students, _ = load_grades(files.grades, course)
    write_audit(tmp_path / "a.json", course, evaluate(course, students), [files.course, files.grades], students)
    assert "درجات متين!C2:C7" in (tmp_path / "a.json").read_text(encoding="utf-8")


def test_the_command_makes_either(files, tmp_path):
    assert main(["template", str(files.course), "--out", str(tmp_path / "e.xlsx")]) == 0
    assert main(["template", str(files.course), "--arabic", "--out", str(tmp_path / "a.xlsx")]) == 0
    assert [load_workbook(tmp_path / n).sheetnames[0] for n in ("e.xlsx", "a.xlsx")] == ["Grades", "درجات متين"]


# --- What was found


def test_what_was_found(files, course):
    files.write_grades(ARABIC, HEADS, "درجات متين")
    assert look(files.grades, course) == {
        "file": "grades.xlsx", "students": 6, "active": 5, "away": {"withdrawn": 1}, "marks": 18, "absent": 1, "excused": 1, "unchosen": 0,
        "averages": [["Midterm exam", "33.7", "40"], ["Final exam", "53.4", "60"]], "empty": 0, "problems": [], "more": 0, "notes": [],
    }  # fmt: skip


def test_empty_cells_are_one_line_and_mistakes_are_named(files, course):
    files.write_grades([["S1", None, None, None, None, None], ["S2", None, 99, 1, 1, "x"], *([f"T{n}", None, 99, 1, 1, 1] for n in range(9))], HEADS, "درجات متين")
    seen = look(files.grades, course)
    assert (seen["empty"], len(seen["problems"]), seen["more"], seen["students"]) == (4, 5, 6, 0)
    assert "C3" in seen["problems"][0] and "99" not in str(seen)


def test_the_window_shows_it_before_the_start(files):
    files.write_grades(ARABIC, HEADS, "درجات متين")
    app = App()
    assert app.marks() == []
    app._files.update(course=files.course, grades=files.grades)
    assert app.marks() == []  # the course is not approved
    app._approved = True
    assert [m["active"] for m in app.marks()] == [5]
    assert app.status()["phase"] == "files"


def test_the_window_makes_the_arabic_file(files):
    app = App()
    app._files.update(course=files.course)
    app._approved = True
    app.template()
    assert load_workbook(app._files["grades"]).sheetnames[0] == "درجات متين"
