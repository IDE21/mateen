import json

import pytest
from conftest import GOLDEN_ROWS
from openpyxl import load_workbook

from mateen.assessment import evaluate
from mateen.drafts import Row, facts, fingerprint, places, read_drafts, suggest, write_drafts
from mateen.inputs import load_course, load_grades
from mateen.model import InputError


@pytest.fixture
def case(files):
    def _case(rows=GOLDEN_ROWS):
        files.write_grades(rows)
        course = load_course(files.course)
        return course, evaluate(course, load_grades(files.grades, course)[0])

    return _case


def answer(place, **changes):
    """What a well-behaved model returns for one place."""
    values = {name: f"{name} text" for name in place.schema["properties"]}
    return values | {k: v for k, v in changes.items() if k in values}


def test_places_cover_the_written_fields(case):
    names = [p.name for p in places(*case())]
    assert names == [
        "Comment on Student Grades", "CLO 1.1", "CLO 2.1", "Recommendations", "Improvement plan",
    ]  # fmt: skip


def test_no_plan_when_every_target_is_met(case):
    course, results = case([["S1", None, 20, 20, 30, 30]])
    assert "Improvement plan" not in [p.name for p in places(course, results)]


def test_facts_hold_no_student_data(case):
    course, results = case([["KEY-ALPHA", None, 17, 20, 30, 30], ["KEY-BETA", "withdrawn"]])
    text = json.dumps(facts(course, results)) + "".join(p.prompt for p in places(course, results))
    assert "KEY-" not in text and "17" not in text


def test_facts_state_whether_the_target_was_met(case):
    first, second = facts(*case())["clos"]
    assert (first["target"], first["actual"], first["result"]) == ("75.0%", "60.0%", "target not met")
    assert (first["achieved"], first["counted"]) == (3, 5)
    assert second["result"] == "target met"


def test_mateen_writes_the_figures(case):
    rows, _ = suggest(places(*case()), answer)
    clo = next(r for r in rows if r.place == "CLO 1.1")
    assert clo.text == (
        "3 of 5 students counted achieved this outcome (60.0%); the target is 75.0%, so it was not met. "
        "comment text"
    )
    assert clo.question == "question text"


def test_unknown_number_is_retried_then_dropped(case):
    calls = []

    def model(place):
        calls.append(place.name)
        return answer(place, comment="About 42% struggled.") if place.name == "CLO 1.1" else answer(place)

    rows, dropped = suggest(places(*case()), model)
    assert calls.count("CLO 1.1") == 2 and dropped == ["CLO 1.1"]
    assert "CLO 1.1" not in [r.place for r in rows]


@pytest.mark.parametrize("text", ["Only 60.0% achieved it.", "Only 60% achieved it.", "3 of 5 did."])
def test_numbers_from_the_results_are_kept(case, text):
    rows, dropped = suggest(places(*case()), lambda p: answer(p, comment=text))
    assert "CLO 1.1" in [r.place for r in rows]


def test_empty_answer_is_dropped(case):
    _, dropped = suggest(places(*case()), lambda p: answer(p, comment="  "))
    assert "CLO 1.1" in dropped


@pytest.fixture
def saved(case, tmp_path):
    """A drafts file, plus a way to type into it as the instructor would."""
    course, results = case()
    path = tmp_path / "drafts.xlsx"
    write_drafts(path, suggest(places(course, results), answer)[0], fingerprint(course, results), "m.gguf")

    def edit(place, **cells):
        wb = load_workbook(path)
        ws = wb["Drafts"]
        heads = {c.value: c.column for c in ws[1]}
        row = next(r[0].row for r in ws.iter_rows(min_row=2) if r[0].value == place)
        for head, value in cells.items():
            ws.cell(row, heads[head.replace("_", " ")]).value = value
        wb.save(path)

    return path, course, results, edit


def test_nothing_is_accepted_by_default(saved):
    path, course, results, _ = saved
    assert read_drafts(path, course, results).rows == ()


def test_accepted_rows_come_back_with_edits(saved):
    path, course, results, edit = saved
    edit("CLO 1.1", Text="My words", Decision="Accept")
    edit("CLO 2.1", Decision="reject")
    edit("Improvement plan", Decision="accept")
    drafts = read_drafts(path, course, results)
    assert drafts.rows == (
        Row("CLO 1.1", "My words"),
        Row("Improvement plan", "recommendation text", "actions text", "support text"),
    )
    assert drafts.model == "m.gguf"


def test_changed_results_refuse_old_drafts(saved, case):
    path, *_ = saved
    with pytest.raises(InputError, match="different results"):
        read_drafts(path, *case(GOLDEN_ROWS[:4]))


@pytest.mark.parametrize(
    "cells, message",
    [
        ({"Decision": "maybe"}, "accept or reject"),
        ({"Decision": "accept", "Text": None}, "empty"),
        ({"Decision": "accept", "Text": "=1+1"}, "formula"),
        ({"Place": "CLO 9.9", "Decision": "accept"}, "not a place"),
        ({"Place": "CLO 2.1", "Decision": "accept"}, "more than once"),
    ],
)
def test_bad_rows_name_the_cell(saved, cells, message):
    path, course, results, edit = saved
    edit("CLO 2.1", Decision="accept")
    edit("CLO 1.1", **cells)
    with pytest.raises(InputError, match=message) as e:
        read_drafts(path, course, results)
    assert "Drafts!" in str(e.value.problems)


def test_not_a_drafts_file(files, case):
    course, results = case()
    with pytest.raises(InputError, match="mateen draft"):
        read_drafts(files.grades, course, results)


def test_existing_file_is_kept(saved):
    path, course, results, _ = saved
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_drafts(path, [], "x", "m.gguf")
    assert path.read_bytes() == before


def test_model_text_is_never_a_formula(case, tmp_path):
    course, results = case()
    path = tmp_path / "d.xlsx"
    write_drafts(path, [Row("Recommendations", "=HYPERLINK(1)")], "x", "m.gguf")
    assert load_workbook(path)["Drafts"]["C2"].data_type == "s"
