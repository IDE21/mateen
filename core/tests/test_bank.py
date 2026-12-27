"""The question bank: what the instructor approved once, for the exams that come. All questions are invented."""

# ruff: noqa: F811

import json
import os
from datetime import date
from fractions import Fraction

import pytest
from test_bubbles import folder, pictures  # noqa: F401
from test_transfer import app, fill_exam  # noqa: F401

from mateen.app import App
from mateen.bank import MOST, Bank, same

DAY = date(2026, 12, 27)


def entry(n: int, **changes) -> dict:
    return {"kind": "choice", "question": f"Question {n}?", "options": ["a", "b", "c", "d"], "right": 1, "answer": "", "points": [], "mark": Fraction(3, 2),
            "source": "Fact.", "place": "w1.pptx, slide 2", "deep": False, "outcome": "1.1"} | changes  # fmt: skip


def test_what_goes_in_stays(tmp_path):
    bank = Bank(tmp_path / "home" / "bank.json")
    assert bank.put([entry(1), entry(2)], "CS 101", {same(entry(1)): DAY}) == (2, 0)
    seen = Bank(tmp_path / "home" / "bank.json").entries()
    assert [(e["question"], e["course"], e["mark"], e["used"]) for e in seen] == [("Question 1?", "CS 101", Fraction(3, 2), ["2026-12-27"]), ("Question 2?", "CS 101", Fraction(3, 2), [])]
    if os.name != "nt":
        assert (tmp_path / "home" / "bank.json").stat().st_mode & 0o777 == 0o600


def test_the_same_question_is_there_once_with_the_last_words(tmp_path):
    bank = Bank(tmp_path / "bank.json")
    bank.put([entry(1)], "CS 101", {same(entry(1)): DAY})
    assert bank.put([entry(1, question=" Question  1? ", right=2)], "CS 101", {}) == (0, 1)
    assert bank.put([entry(1)], "CS 202", {}) == (1, 0)  # another course has its own
    first, second = bank.entries()
    assert first["right"] == 2 and first["used"] == ["2026-12-27"] and first["id"] != second["id"]


def test_questions_that_only_look_alike_stay_apart(tmp_path):
    bank = Bank(tmp_path / "bank.json")
    alike = [entry(1, question="Which is right?"), entry(1, question="Which is right?", options=["e", "f", "g", "h"]),
             entry(1, question="What is 2+3?"), entry(1, question="What is 2-3?"), entry(1, question="What is 2+3?", kind="problem", options=[], right=None)]  # fmt: skip
    assert bank.put(alike, "CS 101", {}) == (5, 0)


def test_when_it_was_used(tmp_path):
    bank = Bank(tmp_path / "bank.json")
    bank.put([entry(1), entry(2)], "CS 101", {})
    bank.use([entry(2), entry(3)], DAY)
    bank.use([entry(2)], DAY)
    assert [e["used"] for e in bank.entries()] == [[], ["2026-12-27"]]


def test_a_damaged_bank_is_set_aside_and_never_written_over(tmp_path):
    path = tmp_path / "bank.json"
    path.write_text("{broken")
    bank = Bank(path)
    assert bank.entries() == [] and (tmp_path / "bank-damaged.json").read_text() == "{broken"
    path.write_text("[broken")
    assert Bank(path).entries() == [] and len(list(tmp_path.glob("bank-damaged*.json"))) == 2  # the earlier one stays


def test_one_bad_question_does_not_take_the_others(tmp_path):
    path = tmp_path / "bank.json"
    Bank(path).put([entry(1), entry(2), entry(3)], "CS 101", {})
    data = json.loads(path.read_text())
    data[1]["right"] = 9
    path.write_text(json.dumps(data))
    assert [e["question"] for e in Bank(path).entries()] == ["Question 1?", "Question 3?"]
    assert (tmp_path / "bank-damaged.json").exists()


def test_a_bank_that_cannot_be_read_is_not_replaced(tmp_path, monkeypatch):
    path = tmp_path / "bank.json"
    Bank(path).put([entry(1)], "CS 101", {})
    before = path.read_bytes()

    def refuse(*about, **more):
        raise PermissionError

    with monkeypatch.context() as m:
        m.setattr(type(path), "read_text", refuse)
        bank = Bank(path)
    with pytest.raises(OSError):
        bank.put([entry(2)], "CS 101", {})
    assert path.read_bytes() == before


def test_a_full_disk_changes_nothing(tmp_path, monkeypatch):
    import mateen.bank

    bank = Bank(tmp_path / "bank.json")
    bank.put([entry(1)], "CS 101", {})

    def full(*about):
        raise OSError

    monkeypatch.setattr(mateen.bank, "save_own", full)
    with pytest.raises(OSError):
        bank.put([entry(2)], "CS 101", {})
    with pytest.raises(OSError):
        bank.drop([1])
    assert len(bank.entries()) == 1


def test_the_bank_has_an_end(tmp_path):
    bank = Bank(tmp_path / "bank.json")
    bank.put([entry(n) for n in range(MOST)], "CS 101", {})
    with pytest.raises(ValueError):
        bank.put([entry(MOST)], "CS 101", {})
    assert bank.put([entry(1, right=0)], "CS 101", {}) == (0, 1)


# --- From the exam page


def course(app) -> str:
    return app.status()["outline"]["course"]


def test_the_approved_questions_go_in_and_come_back_to_another_exam(app, folder):
    fill_exam(app, outcome="1.1")
    app._exam.reopen(1)
    name = course(app)
    assert name and app.status()["exam"]["bank"]["size"] == 0
    assert app.bank_put(name) == {"why": "", "added": 12, "changed": 0}  # 13 questions, and one is not approved
    assert app.status()["exam"]["bank"]["size"] == 12 and str(folder) not in json.dumps(app.bank())
    app.exam_clear()
    again = App(engine="absent-engine", memory=folder / "home" / "settings.json")
    again._open_course(folder / "course.xlsx")
    seen = again.bank()
    essay = next(e for e in seen if e["kind"] == "essay")
    assert essay["mark"] == "2" and essay["points"] == ["One", "Two"]
    assert again.bank_take([essay["id"], seen[0]["id"], 999]) == {"why": "", "added": 2, "there": 0}
    items = again.status()["exam"]["items"]
    assert len(items) == 2 and all(i["approved"] and i["outcome"] == "1.1" for i in items) and len({i["id"] for i in items}) == 2
    assert again.bank_take([essay["id"]]) == {"why": "", "added": 0, "there": 1}
    again._ask = lambda kind: str(folder)
    assert again.exam_save(0) == ""
    assert sorted(len(e["used"]) for e in again.bank()) == [0] * 10 + [1, 1]
    again._close()


def test_an_outcome_of_another_course_does_not_come_along(app):
    fill_exam(app, outcome="1.1")
    app.bank_put("Another course")
    app.exam_clear()
    app.bank_take([app.bank()[0]["id"]])
    assert app.status()["exam"]["items"][0]["outcome"] == ""


def test_a_question_that_was_printed_goes_in_with_its_day(app):
    fill_exam(app)
    app.exam_save(0)
    app.bank_put("CS 101")
    assert {tuple(e["used"]) for e in app.bank()} == {(date.today().isoformat(),)}


def test_what_the_page_may_not_ask(app):
    assert app.bank_put("CS 101")["why"] == "none"
    fill_exam(app)
    for name in ("", "  ", None, 5, "x" * 201):
        assert app.bank_put(name)["why"] == "course"
    app.bank_put("CS 101")
    for ids in (None, "1", [], [True], ["1"], [[1]]):
        assert app.bank_take(ids)["why"] == "value" and app.bank_drop(ids) == "value"
    first = app.bank()[0]["id"]
    assert app.bank_drop([first]) == "" and first not in [e["id"] for e in app.bank()]


def test_an_exam_does_not_take_more_than_it_can_hold(app):
    app._exam.bank.put([entry(n) for n in range(61)], "CS 101", {})
    assert app.bank_take([e["id"] for e in app.bank()])["why"] == "many" and not app.status()["exam"]["items"]


def test_an_exam_is_made_when_the_bank_cannot_be_written(app, monkeypatch):
    """The day of use is worth less than the exam."""
    import mateen.bank

    fill_exam(app)
    app.bank_put("CS 101")

    def full(*about):
        raise OSError

    monkeypatch.setattr(mateen.bank, "save_own", full)
    assert app.exam_save(0) == "" and app.bank_put("CS 202")["why"] == "locked"


def test_a_new_exam_leaves_the_bank(app):
    fill_exam(app)
    app.bank_put("CS 101")
    app.exam_clear()
    assert len(app.bank()) == 13 and not app.status()["exam"]["items"]
