"""Verdicts that one student, or one link of a question, would change."""

import time
from dataclasses import replace
from fractions import Fraction

import pytest
from conftest import GOLDEN_ROWS

from mateen.app import App
from mateen.assessment import CloseCall, close_calls, evaluate
from mateen.cli import main
from mateen.inputs import load_course, load_grades


@pytest.fixture
def calls(files):
    def _calls(rows, target=Fraction(3, 4)):
        files.write_grades(rows)
        course = load_course(files.course)
        course = replace(course, clos=tuple(replace(c, target=target) for c in course.clos))
        students, _ = load_grades(files.grades, course)
        return close_calls(course, students)

    return _calls


FULL, NONE = [20, 20, 30, 30], [0, 0, 0, 0]


def rows(good, bad):
    return [[f"S{n}", None, *(FULL if n < good else NONE)] for n in range(good + bad)]


@pytest.mark.parametrize("good, bad, near", [(8, 2, True), (7, 3, True), (9, 1, False), (6, 4, False), (75, 25, True), (74, 26, True), (76, 24, False), (73, 27, False)])
def test_one_student_is_enough_only_beside_the_target(calls, good, bad, near):
    assert calls(rows(good, bad)) == ({"1.1": CloseCall(True, ()), "2.1": CloseCall(True, ())} if near else {})


def test_a_question_that_carries_the_verdict_is_named(calls):
    # Outcome 1.1: without f1 everybody has it, without m1 nobody
    weak = [[f"S{n}", None, 20, 20, 0, 30] for n in range(10)]
    assert calls(weak) == {"1.1": CloseCall(False, ("f1",))}


def test_the_only_question_of_an_outcome_is_not_named(files, calls):
    files.edit_course('id = "f1"\nassessment = "final"\nmax = 30\nclo = "1.1"', 'id = "f1"\nassessment = "final"\nmax = 30\nclo = "2.1"')
    assert "1.1" not in calls([[f"S{n}", None, 0, 20, 30, 30] for n in range(10)])


def test_no_verdict_no_warning(files, calls):
    assert calls(rows(7, 3), target=None) == {}
    assert calls([["S1", "withdrawn", None, None, None, None]]) == {}


def test_it_agrees_with_calculating_everything_again(files, calls):
    """The warning is worked out apart from the report, so the two are compared."""
    files.write_grades(GOLDEN_ROWS)
    course = load_course(files.course)
    students, _ = load_grades(files.grades, course)
    met = {r.clo.code: r.met_target for r in evaluate(course, students).clos}
    slow = {}
    for clo in course.clos:
        for item in (i for i in course.items if i.clo == clo.code):
            other = next(c.code for c in course.clos if c is not clo)
            moved = replace(course, items=tuple(replace(i, clo=other) if i is item else i for i in course.items))
            again = next(r.met_target for r in evaluate(moved, students).clos if r.clo.code == clo.code)
            if again is not None and again != met[clo.code]:
                slow.setdefault(clo.code, []).append(item.id)
    assert {k: list(v.items) for k, v in close_calls(course, students).items() if v.items} == slow


def test_a_large_course_does_not_wait(files):
    files.write_grades(GOLDEN_ROWS)
    course = load_course(files.course)
    one, _ = load_grades(files.grades, course)
    items = tuple(replace(i, id=f"{i.id}_{n}") for n in range(15) for i in course.items)
    students = [replace(one[0], key=str(k), scores={i.id: Fraction(k % 20) for i in items}) for k in range(300)]
    began = time.time()
    close_calls(replace(course, items=items), students)
    assert time.time() - began < 5


def test_the_page_and_the_command_tell_the_instructor(files, capsys, tmp_path):
    files.write_grades(rows(7, 3))
    app = App()
    app._files.update(course=files.course, grades=files.grades)
    app.start()
    app._thread.join()
    assert [r["close"] for r in app.status()["results"]] == [{"student": True, "items": []}] * 2
    assert main(["build", str(files.course), str(files.grades), "--out", str(tmp_path / "out")]) == 0
    assert "Outcome 1.1: one student more or fewer would change whether its target is met." in capsys.readouterr().err


def test_an_outcome_far_from_its_target_says_nothing(files):
    files.write_grades(rows(10, 0))
    app = App()
    app._files.update(course=files.course, grades=files.grades)
    app.start()
    app._thread.join()
    assert [r["close"] for r in app.status()["results"]] == [None, None]
