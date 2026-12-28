import pytest
from conftest import GOLDEN_ROWS
from openpyxl import load_workbook

from mateen.assessment import evaluate
from mateen.inputs import load_course, load_grades
from mateen.matrix import write_matrix


@pytest.fixture
def build(files, tmp_path):
    def _build(rows=GOLDEN_ROWS):
        files.write_grades(rows)
        course = load_course(files.course)
        students, _ = load_grades(files.grades, course)
        results = evaluate(course, students)
        path = tmp_path / "matrix.xlsx"
        write_matrix(path, course, students, results)
        return path, results

    return _build


def summary(wb):
    """Labelled summary rows of the Achievement sheet: {label: [value per CLO]}."""
    rows = {}
    for row in wb["Achievement"].iter_rows(values_only=True):
        if row[0] in ("Target", "Students achieved", "Students counted", "Actual level"):
            rows[row[0]] = [v for v in row[1:] if v is not None]
    return rows


def check_matches_engine(wb, results):
    s = summary(wb)
    assert s["Students achieved"] == [c.achieved for c in results.clos]
    assert s["Students counted"] == [c.counted for c in results.clos]
    for shown, clo in zip(s["Actual level"], results.clos, strict=True):
        assert shown == ("N/A" if clo.actual is None else pytest.approx(float(clo.actual)))


def test_golden_formulas_match_engine(build, recalc):
    path, results = build()
    wb = recalc(path)
    check_matches_engine(wb, results)
    assert summary(wb)["Actual level"] == pytest.approx([0.6, 0.8])
    assert summary(wb)["Target"] == pytest.approx([0.75, 0.75])
    assert wb.sheetnames == ["Mapping", "Scores", "Points", "Achievement"]
    for ws in wb:
        for row in ws.iter_rows(values_only=True):
            assert not any(isinstance(v, str) and v.startswith("#") for v in row)


def test_levels_are_live_formulas(build):
    ws = load_workbook(build()[0])["Achievement"]
    row = next(r for r in ws.iter_rows() if r[0].value == "Actual level")
    assert [c.data_type for c in row if c.value is not None][1:] == ["f", "f"]


def test_inactive_student_in_the_middle(build, recalc):
    rows = [GOLDEN_ROWS[0], GOLDEN_ROWS[5], *GOLDEN_ROWS[1:5]]
    path, results = build(rows)
    check_matches_engine(recalc(path), results)


def test_similar_codes(files, build, recalc):
    files.write_course(files.course.read_text().replace('"2.1"', '"1.10"'))
    path, results = build()
    check_matches_engine(recalc(path), results)


def test_fractional_threshold(files, build, recalc):
    files.edit_course('max = 20\nclo = "1.1"', 'max = 0.2\nclo = "1.1"')
    files.edit_course('max = 20\nclo = "2.1"', 'max = 0.8\nclo = "1.1"')
    files.edit_course('max = 30\nclo = "1.1"', 'max = 30\nclo = "2.1"')
    path, results = build([["S1", None, 0.1, 0.7, 30, 30], ["S2", None, 0.1, 0.69, 30, 30]])
    assert results.clos[0].achieved == 1
    check_matches_engine(recalc(path), results)


def test_all_withdrawn(build, recalc):
    path, results = build([["S1", "withdrawn"]])
    check_matches_engine(recalc(path), results)


def test_missing_target(files, build, recalc):
    files.edit_course("target = 0.75", "")
    assert summary(recalc(build()[0]))["Target"] == ["Not provided", pytest.approx(0.75)]


def test_text_starting_with_equals_stays_text(files, tmp_path):
    files.edit_course('title = "Data Structures"', 'title = "=1+1"')
    files.edit_course('text = "Explain core structures"', 'text = "=2+2"')
    grades = load_workbook(files.grades)
    grades["Grades"]["A2"] = "=3+3"
    grades["Grades"]["A2"].data_type = "s"  # typed as text in Excel, not a formula
    grades.save(files.grades)
    course = load_course(files.course)
    students, _ = load_grades(files.grades, course)
    path = tmp_path / "matrix.xlsx"
    write_matrix(path, course, students, evaluate(course, students))
    texts = ("=1+1", "=2+2", "=3+3")
    found = [c for ws in load_workbook(path) for r in ws.iter_rows() for c in r if c.value in texts]
    assert {c.value for c in found} == set(texts) and all(c.data_type == "s" for c in found)


def test_float_residue_at_the_threshold(files, build, recalc):
    text = files.course.read_text().replace("max = 20", "max = 1").replace("max = 30", "max = 1")
    files.write_course(text)
    residue = 0.7 + 0.1  # stored as 0.7999999999999999, shown as 0.8
    path, results = build([["S1", None, residue, 0.8, residue, 0.8]])
    assert [c.achieved for c in results.clos] == [1, 1] and results.distribution["B"] == 1
    check_matches_engine(recalc(path), results)


def test_threshold_shows_its_decimals(files, build):
    files.edit_course("mastery_threshold = 0.80", "mastery_threshold = 0.825")
    assert load_workbook(build()[0])["Achievement"]["B1"].number_format == "0.0%"


def test_target_met_row(files, build, recalc):
    def met(rows=GOLDEN_ROWS):
        ws = recalc(build(rows)[0])["Achievement"]
        row = next(r for r in ws.iter_rows(values_only=True) if r[0] == "Target met")
        return [v for v in row[1:] if v is not None]

    assert met() == ["No", "Yes"]
    files.edit_course("target = 0.75", "")
    assert met() == ["N/A", "Yes"]
    assert met([["S1", "withdrawn"]]) == ["N/A", "N/A"]


def test_inactive_scores_are_shown_without_remarks_and_not_counted(build, recalc):
    path, results = build([*GOLDEN_ROWS[:5], ["S6", "withdrawn", 12, "late", None, None]])
    wb = recalc(path)
    assert [c.value for c in wb["Scores"][7]][:5] == ["S6", "withdrawn", 12, None, None]
    assert [c.counted for c in results.clos] == [5, 5]
    check_matches_engine(wb, results)


def test_a_code_does_not_touch_the_number_beside_it(build):
    """5.00 and 1.1 in cells that touch are read as 5.001.1."""
    ws = load_workbook(build()[0])["Mapping"]
    assert {ws.cell(r, c).alignment.horizontal for r in range(6, ws.max_row + 1) for c in (6, 7)} == {"center"}


def test_the_first_lines_begin_in_the_page(build):
    """An Arabic name goes to the right by itself, and what is before the column is not printed."""
    ws = load_workbook(build()[0])["Mapping"]
    assert [ws.cell(r, 1).alignment.horizontal for r in (1, 2, 3)] == ["left"] * 3
