"""The entry sheet made from the instructor's own student list."""

import re

import pytest
from openpyxl import Workbook, load_workbook

from mateen.cli import main
from mateen.inputs import load_course, load_grades
from mateen.model import InputError

HEADS = ["م", "الرقم الجامعي", "اسم الطالب", "Midterm exam", "final"]
ROWS = [[1, 443000001, "طالب أول", 40, 60], [2, 443000002, "طالبة ثانية", 26, 39], [3, 443000003, "طالب ثالث", None, None]]
ENTRY = ["student_key", "student_id", "name", "status", "m1", "m2", "mid total", "f1", "f2", "final total"]


@pytest.fixture
def make(files, tmp_path):
    def _make(rows=ROWS, heads=HEADS, above=2, code=0):
        wb = Workbook()
        for n in range(above):
            wb.active.append([f"كلية {n}"])
        wb.active.append(heads)
        for row in rows:
            wb.active.append(row)
        for cells in wb.active.iter_rows():
            for c in cells:
                if isinstance(c.value, str):
                    c.data_type = "s"
        wb.save(tmp_path / "list.xlsx")
        out = tmp_path / "entry.xlsx"
        args = ["template", str(files.course), "--students", str(tmp_path / "list.xlsx"), "--out", str(out)]
        assert main(args) == code
        return out

    return _make


def fill(path, marks):
    """marks: one list per student, in the order m1, m2, f1, f2."""
    wb = load_workbook(path)
    ws = wb["Grades"]
    at = {c.value: c.column for c in ws[1]}
    for row, values in enumerate(marks, 2):
        for item, value in zip(("m1", "m2", "f1", "f2"), values, strict=True):
            ws.cell(row, at[item]).value = value
    wb.save(path)
    return at


GOOD = [[20, 20, 30, 30], [16, 10, 24, 15], ["absent", 5, 3, 4]]


def test_every_student_gets_a_row_with_a_random_code(make, capsys):
    ws = load_workbook(make())["Grades"]
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == ENTRY
    assert [r[1:3] for r in rows[1:]] == [(str(r[1]), r[2]) for r in ROWS]
    keys = [r[0] for r in rows[1:]]
    assert len(set(keys)) == 3 and all(re.fullmatch(r"[A-Z][A-Z2-9]{4}", k) for k in keys)
    assert [(r[6], r[9]) for r in rows[1:]] == [(40, 60), (26, 39), (None, None)]
    assert "3 students" in capsys.readouterr().err


def test_codes_differ_between_runs(make, tmp_path):
    first = [c.value for c in load_workbook(make())["Grades"]["A"]]
    (tmp_path / "entry.xlsx").unlink()
    assert first != [c.value for c in load_workbook(make())["Grades"]["A"]]


def test_filled_sheet_builds_and_no_name_leaves_it(make, files, tmp_path):
    entry, out = make(), tmp_path / "out"
    fill(entry, GOOD)
    assert main(["build", str(files.course), str(entry), "--out", str(out)]) == 0
    students, warnings = load_grades(entry, load_course(files.course))
    assert not warnings and not any("443" in s.key or "طالب" in s.key for s in students)
    book = load_workbook(out / "matrix.xlsx")
    text = str([[c.value for r in ws for c in r] for ws in book]) + (out / "audit.json").read_text()
    assert "طالب" not in text and "443000" not in text


def test_matrix_order_does_not_follow_the_class_list(make, files, tmp_path):
    entry, out = make(), tmp_path / "out"
    fill(entry, GOOD)
    main(["build", str(files.course), str(entry), "--out", str(out)])
    keys = {s.key for s in load_grades(entry, load_course(files.course))[0]}
    for ws in load_workbook(out / "matrix.xlsx"):
        shown = [c.value for c in ws["A"] if c.value in keys]
        assert shown == sorted(shown)


def test_marks_that_do_not_add_up_name_the_cell(make, files):
    entry = make()
    fill(entry, [[20, 19, 30, 30], *GOOD[1:]])
    with pytest.raises(InputError) as e:
        load_grades(entry, load_course(files.course))
    assert e.value.problems == [
        "entry.xlsx Grades!G2: the marks add up to 39 but the total says 40. Check the marks and the total."
    ]


def test_excused_item_leaves_the_total_unchecked(make, files):
    entry = make()
    fill(entry, [["excused", 20, 30, 30], *GOOD[1:]])
    assert len(load_grades(entry, load_course(files.course))[0]) == 3


@pytest.mark.parametrize("bad", ["forty", "=20+20", 41, -1])
def test_bad_total(make, files, bad):
    entry = make()
    at = fill(entry, GOOD)
    wb = load_workbook(entry)
    wb["Grades"].cell(2, at["mid total"]).value = bad
    wb.save(entry)
    with pytest.raises(InputError, match=r"Grades!G2"):
        load_grades(entry, load_course(files.course))


def test_wrong_total_turns_red_in_excel(make, recalc, tmp_path):
    entry = make()
    fill(entry, [[20, 19, 30, 30], GOOD[1], [None, 5, 3, 4]])
    wb = load_workbook(entry)
    ws = wb["Grades"]
    rule = next(r.rules[0] for r in ws.conditional_formatting if str(r.sqref).startswith("G2"))
    for row in (2, 3, 4):
        ws.cell(row, 20).value = "=" + re.sub(r"([A-Z])2\b", rf"\g<1>{row}", rule.formula[0])
    wb.save(tmp_path / "check.xlsx")
    checked = recalc(tmp_path / "check.xlsx")["Grades"]
    assert [checked.cell(r, 20).value for r in (2, 3, 4)] == [True, False, False]


def test_footer_without_a_number_is_left_out_and_said(make, capsys):
    ws = load_workbook(make([*ROWS, [None, None, "المتوسط", 33, 49]]))["Grades"]
    assert ws.max_row == 4
    err = capsys.readouterr().err
    assert "row 7" in err and "المتوسط" not in err


def test_names_only_list(make):
    ws = load_workbook(make([["طالب أول"], ["طالب ثان"]], ["الإسم"], above=0))["Grades"]
    assert [c.value for c in ws[1]][:3] == ["student_key", "name", "status"]


def test_missing_totals_are_said(make, capsys):
    make([r[:4] for r in ROWS], HEADS[:4])
    assert "Final exam" in capsys.readouterr().err


@pytest.mark.parametrize(
    "rows, heads, expected",
    [
        ([[1, 2]], ["a", "b"], "student name or number"),
        ([], HEADS, "no students"),
        ([ROWS[0], ROWS[0]], HEADS, "B5"),
        ([[1, 443000001, "طالب أول", 41, 60]], HEADS, "D4"),
    ],
)
def test_bad_list_writes_nothing(make, capsys, rows, heads, expected):
    assert not make(rows, heads, code=2).exists()
    err = capsys.readouterr().err
    assert expected in err and "طالب" not in err and "443" not in err


def test_names_starting_with_equals_stay_text(make):
    cell = load_workbook(make([[1, 443000001, "=1+1", 40, 60]]))["Grades"]["C2"]
    assert cell.value == "=1+1" and cell.data_type == "s"


def test_totals_on_another_scale_are_not_copied(make, files, capsys):
    files.edit_course("max = 30", "max = 40")  # final: weight 60, questions out of 70
    ws = load_workbook(make())["Grades"]
    assert [ws.cell(2, 7).value, ws.cell(2, 10).value] == [40, None]
    err = capsys.readouterr().err
    assert "Final exam" in err and "70" in err and "60" in err


@pytest.mark.parametrize("taken", ["name", "student_id", "mid total", "status"])
def test_item_id_cannot_take_a_sheet_heading(files, taken):
    files.edit_course('id = "m1"', f'id = "{taken}"')
    with pytest.raises(InputError, match="heading"):
        load_course(files.course)
