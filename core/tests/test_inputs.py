from fractions import Fraction

import pytest
from openpyxl import load_workbook

from mateen.inputs import load_course, load_grades
from mateen.model import InputError


def course_problems(files):
    with pytest.raises(InputError) as e:
        load_course(files.course)
    return e.value.problems


def grade_problems(files, rows, **kw):
    files.write_grades(rows, **kw)
    course = load_course(files.course)
    with pytest.raises(InputError) as e:
        load_grades(files.grades, course)
    return e.value.problems


def test_golden_loads(files):
    c = load_course(files.course)
    students, warnings = load_grades(files.grades, c)
    assert c.threshold == Fraction(4, 5) and len(students) == 6 and warnings == []
    assert students[1].scores["m1"] == Fraction(16)
    assert students[3].scores["m1"] == "absent" and students[5].status == "withdrawn"
    assert students[0].status == "active" and students[0].row == 2


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ("weight = 40", "weight = 30", "90"),
        ('max = 20\nclo = "1.1"', 'max = 20\nclo = "9.9"', "m1"),
        ("max = 20", "max = 0", "m1"),
        ('id = "m2"', 'id = "m1"', "m1"),
        ('code = "2.1"', 'code = "1.1"', "1.1"),
        ('id = "final"', 'id = "mid"', "mid"),
        ('code = "1.1"', "code = 1.1", "code"),
        ("target = 0.75", "target = 75", "target"),
        ("mastery_threshold = 0.80", "mastery_threshold = 80", "mastery_threshold"),
        ("mastery_threshold = 0.80", "mastery_threshold = nan", "mastery_threshold"),
        ('domain = "skills"', 'domain = "skill"', "domain"),
        ('section = "01"\n', "", "section"),
        ("[policy]", "[policies]", "policy"),
        ("[course]", "[course", "TOML"),
    ],
)
def test_bad_course_file(files, old, new, expected):
    files.edit_course(old, new)
    problems = course_problems(files)
    assert any(expected in p for p in problems), problems


def test_clo_without_items(files):
    files.edit_course(
        "[[items]]",
        '[[clos]]\ncode = "3.1"\ndomain = "values"\ntext = "t"\nplo = "V3"\n\n[[items]]',
    )
    assert any("3.1" in p for p in course_problems(files))


def test_assessment_without_items(files):
    files.edit_course(
        "[[clos]]", '[[assessments]]\nid = "quiz"\nname = "Quiz"\nweight = 0\n\n[[clos]]'
    )
    assert any("quiz" in p for p in course_problems(files))


def test_target_is_optional(files):
    files.edit_course("target = 0.75", "")
    assert load_course(files.course).clos[0].target is None


GOOD = ["S1", None, 20, 20, 30, 30]


@pytest.mark.parametrize("bad", [None, 20.5, -1, "late", "=10+5", True])
def test_bad_score_names_the_cell(files, bad):
    problems = grade_problems(files, [["S1", None, bad, 20, 30, 30]])
    assert len(problems) == 1 and "C2" in problems[0]


def test_missing_item_column(files):
    problems = grade_problems(files, [GOOD[:5]], header=["student_key", "status", "m1", "m2", "f1"])
    assert any("f2" in p for p in problems)


def test_unknown_column(files):
    header = ["student_key", "status", "m1", "m2", "f1", "f2", "Name"]
    problems = grade_problems(files, [GOOD + ["x"]], header=header)
    assert len(problems) == 1 and "G1" in problems[0] and "Name" not in problems[0]


def test_missing_heading_row_shows_no_student_data(files):
    problems = grade_problems(files, [GOOD], header=["KEY-SECRET", "active", 20, 20, 30, 30])
    assert len(problems) == 1 and "row 1" in problems[0] and "KEY-SECRET" not in problems[0]


def test_duplicate_column(files):
    header = ["student_key", "status", "m1", "m2", "f1", "f2", "f2"]
    assert any("f2" in p for p in grade_problems(files, [GOOD + [1]], header=header))


def test_duplicate_student_key(files):
    problems = grade_problems(files, [GOOD, GOOD])
    assert any("A3" in p for p in problems) and not any("S1" in p for p in problems)


def test_missing_student_key(files):
    assert any("A2" in p for p in grade_problems(files, [[None, *GOOD[1:]]]))


def test_unknown_status(files):
    assert any("B2" in p for p in grade_problems(files, [["S1", "gone", 20, 20, 30, 30]]))


def test_no_students(files):
    assert any("Grades" in p for p in grade_problems(files, []))


def test_missing_sheet(files):
    assert any("Grades" in p for p in grade_problems(files, [GOOD], sheet="Sheet1"))


def test_not_a_workbook(files):
    files.grades.write_text("hello")
    with pytest.raises(InputError):
        load_grades(files.grades, load_course(files.course))


def test_missing_files(files):
    course = load_course(files.course)
    files.grades.unlink()
    with pytest.raises(InputError):
        load_grades(files.grades, course)
    files.course.unlink()
    assert course_problems(files)


def test_all_problems_reported_together(files):
    assert len(grade_problems(files, [["S1", None, None, 99, 30, 30]])) == 2


def test_trailing_blank_rows_ignored(files):
    wb = load_workbook(files.grades)
    wb["Grades"]["A20"] = " "
    wb.save(files.grades)
    students, _ = load_grades(files.grades, load_course(files.course))
    assert len(students) == 6


def test_text_values_are_case_insensitive(files):
    files.write_grades([["S1", " Active ", "Absent", " EXCUSED", 30, 30]])
    (s,), _ = load_grades(files.grades, load_course(files.course))
    assert (s.status, s.scores["m1"], s.scores["m2"]) == ("active", "absent", "excused")


@pytest.mark.parametrize("key", [443001234, "443001234"])
def test_university_id_warns(files, key):
    files.write_grades([[key, *GOOD[1:]]])
    _, warnings = load_grades(files.grades, load_course(files.course))
    assert "A2" in warnings[0] and "443001234" not in warnings[0]


@pytest.mark.parametrize("section, field", [("course", "title"), ("policy", "mastery_threshold")])
def test_empty_section_is_an_error(files, section, field):
    text = files.course.read_text()
    start = text.index(f"[{section}]") + len(section) + 2
    files.write_course(text[:start] + "\n" + text[text.index("\n[", start) :])
    assert any(field in p for p in course_problems(files))


@pytest.mark.parametrize("old, new", [('"1.1"', '"k1"'), ('"mid"', '"FINAL"')])
def test_ids_differing_only_by_case_rejected(files, old, new):
    # Excel compares text without case, so the workbook would merge them.
    text = files.course.read_text().replace('"2.1"', '"K1"').replace(old, new)
    files.write_course(text)
    assert any(new.strip('"') in p for p in course_problems(files))


def test_percent_formatted_score_rejected(files):
    wb = load_workbook(files.grades)
    wb["Grades"]["C2"] = 0.9
    wb["Grades"]["C2"].number_format = "0%"
    wb.save(files.grades)
    with pytest.raises(InputError) as e:
        load_grades(files.grades, load_course(files.course))
    assert "C2" in e.value.problems[0]


def test_formula_student_key_rejected(files):
    problems = grade_problems(files, [['="S"&ROW()', *GOOD[1:]]])
    assert len(problems) == 1 and "A2" in problems[0] and "formula" in problems[0]


def test_control_character_in_course_text_rejected(files):
    files.edit_course('title = "Data Structures"', 'title = "Data\\u0001Structures"')
    assert any("title" in p for p in course_problems(files))


@pytest.mark.parametrize(
    "extra, field",
    [
        ("[report]\nsections = 0", "sections"),
        ("[report]\nsections = 1.5", "sections"),
        ("[report]\nlocation = 5", "location"),
        ('[report]\ndate = "yesterday"', "date"),
        ('[report]\nfirst_offering = "yes"', "first_offering"),
        ('[report]\nlocaton = "Main campus"', "locaton"),
        ("report = 5", "report"),
        ("[[previous_actions]]\nachieved = 0.5", "action"),
        ('[[previous_actions]]\naction = "Add a quiz"', "achieved"),
        ('[[previous_actions]]\naction = "Add a quiz"\nachieved = 80', "achieved"),
        ('[report]\nfirst_offering = true\n[[previous_actions]]\naction = "Add a quiz"\nachieved = 1', "first_offering"),
    ],
)
def test_report_facts_are_checked(files, extra, field):
    # Bare keys belong before the first table of a TOML file.
    files.write_course(f"{extra}\n{files.course.read_text()}")
    with pytest.raises(InputError) as e:
        load_course(files.course)
    assert len(e.value.problems) == 1 and field in e.value.problems[0]
