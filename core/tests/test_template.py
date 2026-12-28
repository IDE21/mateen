from conftest import GOLDEN_ROWS, HEADER
from openpyxl import load_workbook

from mateen.cli import main
from mateen.inputs import load_course, load_grades


def template(files, out):
    return main(["template", str(files.course), "--out", str(out)])


def test_headings_match_the_course(files, tmp_path):
    out = tmp_path / "new" / "grades.xlsx"
    assert template(files, out) == 0
    ws = load_workbook(out)["Grades"]
    assert [c.value for c in ws[1]] == HEADER and ws.max_row == 1


def test_filled_template_builds(files, tmp_path):
    out = tmp_path / "blank.xlsx"
    template(files, out)
    wb = load_workbook(out)
    for r, row in enumerate(GOLDEN_ROWS, 2):
        for c, value in enumerate(row, 1):
            wb["Grades"].cell(r, c).value = value
    wb.save(out)
    course = load_course(files.course)
    assert load_grades(out, course) == load_grades(files.grades, course)
    assert main(["build", str(files.course), str(out), "--out", str(tmp_path / "out")]) == 0


def test_empty_template_is_reported_as_no_students(files, tmp_path, capsys):
    out = tmp_path / "blank.xlsx"
    template(files, out)
    assert main(["build", str(files.course), str(out), "--out", str(tmp_path / "out")]) == 2
    assert "no students" in capsys.readouterr().err


def test_never_overwrites(files, capsys):
    before = files.grades.read_bytes()
    assert template(files, files.grades) == 1
    assert files.grades.read_bytes() == before
    assert "already exists" in capsys.readouterr().err


def test_bad_course_writes_nothing(files, tmp_path):
    files.edit_course("weight = 40", "weight = 30")
    assert template(files, tmp_path / "blank.xlsx") == 2
    assert not (tmp_path / "blank.xlsx").exists()


def test_other_extension_rejected(files, tmp_path, capsys):
    assert template(files, tmp_path / "grades.csv") == 2
    assert ".xlsx" in capsys.readouterr().err
    assert not (tmp_path / "grades.csv").exists()


def test_cells_check_what_is_typed(files, tmp_path):
    out = tmp_path / "blank.xlsx"
    template(files, out)
    checks = load_workbook(out)["Grades"].data_validations.dataValidation
    rules = {str(v.sqref).split(":")[0]: v for v in checks}
    assert set(rules) == {"B2", "C2", "D2", "E2", "F2"}
    assert rules["B2"].formula1 == '"active,withdrawn,denied,in progress,incomplete"'
    assert rules["C2"].formula1 == (
        'OR(C2="absent",C2="excused",C2="غائب",C2="غائبة",C2="معذور",C2="معذورة",AND(ISNUMBER(C2),C2>=0,C2<=20))'
    )
    assert "20" in rules["C2"].prompt


def test_score_rule_evaluates(files, tmp_path, recalc):
    out = tmp_path / "blank.xlsx"
    template(files, out)
    wb = load_workbook(out)
    ws = wb["Grades"]
    rule = next(v for v in ws.data_validations.dataValidation if str(v.sqref).startswith("C2"))
    cases = {20: True, 0: True, "excused": True, "Absent": True, 21: False, -1: False, "late": False}
    for row, value in enumerate(cases, 2):
        ws.cell(row, 3).value = value
        ws.cell(row, 26).value = "=" + rule.formula1.replace("C2", f"C{row}")
    wb.save(tmp_path / "check.xlsx")
    checked = recalc(tmp_path / "check.xlsx")["Grades"]
    assert [checked.cell(row, 26).value for row in range(2, 9)] == list(cases.values())


def test_guide_lists_items_and_ids_stay_text(files, tmp_path):
    files.edit_course('id = "m1"', 'id = "=m1"')
    out = tmp_path / "blank.xlsx"
    assert template(files, out) == 0
    wb = load_workbook(out)
    assert wb["Grades"]["C1"].value == "=m1" and wb["Grades"]["C1"].data_type == "s"
    rows = list(wb["Guide"].iter_rows(values_only=True))
    assert ("=m1", "Midterm exam", 20, "1.1") in [r[:4] for r in rows]


def test_prints_one_page_wide(files, tmp_path):
    out = tmp_path / "blank.xlsx"
    template(files, out)
    for ws in load_workbook(out):
        assert ws.sheet_properties.pageSetUpPr.fitToPage
        assert (ws.page_setup.orientation, ws.page_setup.fitToHeight) == ("landscape", 0)
