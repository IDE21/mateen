from fractions import Fraction

import pytest
from conftest import GOLDEN_ROWS

from mateen.assessment import evaluate, item_weight
from mateen.inputs import load_course, load_grades


def run(files, rows=GOLDEN_ROWS):
    files.write_grades(rows)
    course = load_course(files.course)
    return evaluate(course, load_grades(files.grades, course)[0])


def test_golden(files):
    r = run(files)
    assert [(c.achieved, c.counted, c.actual, c.met_target) for c in r.clos] == [
        (3, 5, Fraction(3, 5), False),
        (4, 5, Fraction(4, 5), True),
    ]
    assert [c.weight for c in r.clos] == [50, 50]
    d = r.distribution
    assert list(d) == (
        "A+|A|B+|B|C+|C|D+|D|F|Denied|In Progress|Incomplete|Pass|Fail|Withdrawn".split("|")
    )
    assert (d["A+"], d["B+"], d["B"], d["D+"], d["Incomplete"], d["Withdrawn"]) == (1,) * 6
    assert (d["Pass"], d["Fail"], r.started, r.completed) == (4, 0, 6, 4)


def test_item_weight_scales(files):
    files.edit_course("max = 20\nclo = \"2.1\"", "max = 60\nclo = \"2.1\"")
    c = load_course(files.course)
    assert [item_weight(c, i) for i in c.items] == [10, 30, 30, 30]


@pytest.mark.parametrize("second, achieved", [(0.7, 1), (0.69, 0)])
def test_exact_threshold_has_no_float_error(files, second, achieved):
    # CLO 1.1 is worth 0.2 + 0.8 = 1 mark; 0.1 + 0.7 is exactly 80% but not in floats.
    files.edit_course('max = 20\nclo = "1.1"', 'max = 0.2\nclo = "1.1"')
    files.edit_course('max = 20\nclo = "2.1"', 'max = 0.8\nclo = "1.1"')
    files.edit_course('max = 30\nclo = "1.1"', 'max = 30\nclo = "2.1"')
    assert run(files, [["S1", None, 0.1, second, 30, 30]]).clos[0].achieved == achieved


def test_similar_codes_kept_apart(files):
    files.write_course(files.course.read_text().replace('"2.1"', '"1.10"'))
    assert [c.achieved for c in run(files).clos] == [3, 4]


def test_fully_excused_not_counted(files):
    r = run(files, [["S1", None, "excused", 20, "excused", 30]])
    assert (r.clos[0].counted, r.clos[0].actual) == (0, None)
    assert r.clos[1].counted == 1


def test_all_withdrawn(files):
    r = run(files, [["S1", "withdrawn"], ["S2", "denied"], ["S3", "incomplete"], ["S4", "in progress"]])
    assert all(c.actual is None and c.met_target is None for c in r.clos)
    d = r.distribution
    assert (d["Withdrawn"], d["Denied"], d["Incomplete"], d["In Progress"]) == (1, 1, 1, 1)
    assert (r.started, r.completed) == (4, 0)


def test_no_target(files):
    files.edit_course("target = 0.75", "")
    assert run(files).clos[0].met_target is None


@pytest.mark.parametrize(
    "f2, grade", [(25, "A+"), (24.9, "A"), (20, "A"), (15, "B+"), (10, "B"), (5, "C+"), (0, "C")]
)
def test_upper_grade_boundaries(files, f2, grade):
    assert run(files, [["S1", None, 20, 20, 30, f2]]).distribution[grade] == 1


@pytest.mark.parametrize("m2, grade", [(15, "D+"), (10, "D"), (9.9, "F")])
def test_lower_grade_boundaries(files, m2, grade):
    r = run(files, [["S1", None, 20, m2, 30, 0]])
    assert r.distribution[grade] == 1
    assert r.distribution["Fail"] == (grade == "F") and r.distribution["Pass"] == (grade != "F")
