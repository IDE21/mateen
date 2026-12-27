"""Checking what Mateen read from inside the window: every edit goes into the same workbook."""

import os

import pytest
from openpyxl import load_workbook
from test_check import FILL, GOLDEN, fill, make, values

from mateen.inputs import load_course
from mateen.model import InputError
from mateen.review import Refused, add, change, confirm, cover_rest, remove, view


@pytest.fixture
def book(tmp_path):
    path = tmp_path / "course.xlsx"
    make(path)
    return path


def find(path, part, field, value):
    return next(r for r in view(path)[part] if r[field] == value)


def test_view_shows_what_was_read(book):
    seen = view(book)
    assert seen["course"]["title"] == {"value": "Database Systems", "source": "specification.docx, table 1, row 1"}
    assert seen["course"]["mastery_threshold"]["value"] == ""
    assert [c["code"] for c in seen["clos"]] == ["1.1", "1.2", "2.1", "2.2", "2.3", "3.1"]
    assert seen["assessments"][0]["weight"] == "10"
    q = seen["questions"][2]
    assert (q["item"], q["marks"], q["outcome"], q["checked"]) == ("midterm_q1", "10", "1.1", False)


def test_the_whole_check_can_be_done_from_the_window(book):
    for field, value in {**FILL, "mastery_threshold": "٨٠٪", "sections": "1"}.items():
        change(book, "course", 0, field, str(value))
    want = load_course(GOLDEN / "course.toml")
    for clo, right in zip(view(book)["clos"], want.clos, strict=True):
        change(book, "clos", clo["row"], "target", f"{float(right.target) * 100:g}")
    change(book, "course", 0, "checked", "yes")
    cover_rest(book)
    confirm(book, [q["row"] for q in view(book)["questions"]])
    got = load_course(book)
    for field in ("title", "assessments", "clos", "items", "threshold", "report"):
        assert getattr(got, field) == getattr(want, field), field


@pytest.mark.parametrize("typed, stored", [("75", 0.75), ("75%", 0.75), ("0.75", 0.75), ("٧٥", 0.75), ("1", 1), ("0.5%", 0.005), ("", None)])
def test_shares_can_be_typed_in_any_usual_way(book, typed, stored):
    change(book, "clos", 2, "target", typed)
    assert load_workbook(book)["Outcomes"]["E2"].value == (stored if stored is None else pytest.approx(stored))


def test_weights_and_marks_are_plain_numbers(book):
    change(book, "assessments", 2, "weight", "25%")
    change(book, "questions", 2, "marks", "٧٫٥")
    assert view(book)["assessments"][0]["weight"] == "25" and view(book)["questions"][0]["marks"] == "7.5"


@pytest.mark.parametrize("part, row, field, value", [
    ("questions", 2, "marks", "ten"), ("questions", 2, "marks", "-1"), ("questions", 2, "marks", "nan"),
    ("clos", 2, "target", "140"), ("clos", 2, "domain", "other"), ("course", 0, "date", "tomorrow"),
    ("questions", 2, "outcome", "9.9"), ("questions", 2, "assessment", "Oral"), ("questions", 2, "text", "a\x07b"),
    ("questions", 2, "source", "x"), ("questions", 2, "note", "x"), ("questions", 2, "checked", "yes"),
    ("questions", 1, "text", "x"), ("questions", 99, "text", "x"), ("questions", "2", "text", "x"),
    ("Guide", 1, "text", "x"), ("course", 0, "nothing", "x"), ("questions", 2, "text", 5), ("questions", 2, "text", "x" * 40000),
])  # fmt: skip
def test_what_is_refused_changes_nothing(book, part, row, field, value):
    before = book.read_bytes()
    with pytest.raises(Refused):
        change(book, part, row, field, value)
    assert book.read_bytes() == before


def test_text_that_looks_like_a_formula_stays_text(book):
    change(book, "questions", 2, "text", "=1+1")
    assert load_workbook(book)["Questions"]["D2"].data_type != "f"
    assert view(book)["questions"][0]["text"] == "=1+1"


@pytest.mark.parametrize("field, value", [("outcome", "2.1"), ("marks", "4"), ("text", "Other"), ("assessment", "Final exam")])
def test_a_changed_question_needs_a_new_yes(book, field, value):
    confirm(book, [2, 3])
    change(book, "questions", 2, field, value)
    assert [q["checked"] for q in view(book)["questions"][:2]] == [False, True]


def test_a_changed_outcome_needs_a_new_yes(book):
    fill(book)
    change(book, "clos", 2, "text", "Another outcome")
    seen = view(book)
    assert seen["course"]["checked"]["value"] == ""
    assert all(q["checked"] == (q["outcome"] != "1.1") for q in seen["questions"])
    fill(book)
    change(book, "clos", 2, "target", "70")  # not in the specification, so nothing to compare again
    assert view(book)["course"]["checked"]["value"] == "yes"


def test_new_codes_and_names_follow_to_the_questions(book):
    change(book, "clos", 2, "code", "1.9")
    change(book, "assessments", 3, "name", "First exam")
    seen = view(book)["questions"]
    assert {q["outcome"] for q in seen} >= {"1.9"} and "1.1" not in {q["outcome"] for q in seen}
    assert sum(q["assessment"] == "First exam" for q in seen) == 4


def test_removing_an_outcome_frees_its_questions(book):
    confirm(book, [2])
    remove(book, "clos", 2)
    seen = view(book)
    assert [c["code"] for c in seen["clos"]] == ["1.2", "2.1", "2.2", "2.3", "3.1"]
    assert seen["questions"][0]["outcome"] == "" and not seen["questions"][0]["checked"]


def test_splitting_a_question(book):
    q = find(book, "questions", "item", "midterm_q3")
    add(book, "questions", q["row"])
    seen = view(book)["questions"]
    at = q["row"] - 2
    assert [s["item"] for s in seen[at - 1 : at + 3]] == ["midterm_q2", "midterm_q3_a", "midterm_q3_b", "midterm_q4"]
    for part in seen[at : at + 2]:  # Mateen does not divide the marks itself
        assert (part["marks"], part["outcome"], part["checked"], part["text"]) == ("", "", False, q["text"])
        assert "20 marks" in part["note"]
    formulas = [c.value for c in load_workbook(book)["Questions"]["F"][1:16]]
    assert all(f"E{n}=" in f for n, f in enumerate(formulas, 2))


@pytest.mark.parametrize("part, count", [("clos", 7), ("assessments", 5), ("questions", 15), ("actions", 1)])
def test_adding_and_removing_a_row(book, part, count):
    before = view(book)[part]
    add(book, part)
    now = view(book)[part]
    assert len(now) == count
    remove(book, part, now[-1]["row"])
    assert view(book)[part] == before


def test_two_added_rows_have_different_names(book):
    add(book, "questions")
    add(book, "questions")
    names = [q["item"] for q in view(book)["questions"]]
    assert len(set(names)) == len(names)


def test_only_complete_questions_are_confirmed(book):
    change(book, "questions", 2, "outcome", "")
    confirm(book, [2, 3, 99])
    assert [q["checked"] for q in view(book)["questions"][:2]] == [False, True]


@pytest.mark.parametrize("note", ["This may not be a question of this course.", "The model stopped before this question.",
                                  "This paper may not belong to this course. The closest outcome is 1.1."])  # fmt: skip
def test_choosing_settles_a_doubt_about_the_course(book, note):
    wb = load_workbook(book)
    wb["Questions"]["G2"] = note
    wb.save(book)
    change(book, "questions", 2, "outcome", "2.1")
    assert view(book)["questions"][0]["note"] == ""


def test_choosing_settles_the_note(book, tmp_path):
    path = tmp_path / "other.xlsx"
    make(path, lambda item, seed: "2.2" if seed == 1 else "1.1")
    assert "tries" in view(path)["questions"][0]["note"]
    change(path, "questions", 2, "outcome", "1.1")
    assert view(path)["questions"][0]["note"] == ""


def test_a_file_of_another_kind_is_refused(files):
    with pytest.raises(InputError):
        view(files.grades)


def test_a_failed_save_leaves_the_file(book, monkeypatch):
    before = book.read_bytes()

    def locked(*a):
        raise PermissionError("open in Excel")

    monkeypatch.setattr("mateen.files.os.replace", locked)
    with pytest.raises(OSError):
        change(book, "questions", 2, "marks", "4")
    assert book.read_bytes() == before and [p.name for p in book.parent.iterdir()] == [book.name]


def test_the_lists_in_excel_cover_added_rows(book):
    add(book, "clos")
    rules = load_workbook(book)["Questions"].data_validations.dataValidation
    assert any("Outcomes!$A$2:$A$300" in r.formula1 for r in rules)
    assert len(values(book, "Outcomes")) == 7


def percent_weights(book):
    """Weights typed as 10% in Excel: the cell holds 0.1 and a percent format."""
    wb = load_workbook(book)
    for n, value in enumerate((0.10, 0.25, 0.20, 0.45), 2):
        wb["Assessments"].cell(n, 2, value).number_format = "0%"
    wb["Assessments"]["B5"].number_format = "General"
    wb["Assessments"]["B5"] = 45
    wb.save(book)


def test_weights_typed_as_percent_in_excel_survive_a_moved_row(book):
    percent_weights(book)
    assert [a["weight"] for a in view(book)["assessments"]] == ["10", "25", "20", "45"]
    remove(book, "assessments", 2)
    assert [a["weight"] for a in view(book)["assessments"]] == ["25", "20", "45"]


def test_a_new_weight_in_a_percent_cell(book):
    percent_weights(book)
    change(book, "assessments", 2, "weight", "15")
    assert view(book)["assessments"][0]["weight"] == "15"


def outcomes(book):
    return {q["item"]: (q["outcome"], q["checked"]) for q in view(book)["questions"]}


def test_a_code_or_name_in_use_is_refused(book):
    before = book.read_bytes()
    clos, assessments = view(book)["clos"], view(book)["assessments"]
    with pytest.raises(Refused):
        change(book, "clos", clos[0]["row"], "code", clos[1]["code"])
    with pytest.raises(Refused):
        change(book, "assessments", assessments[0]["row"], "name", assessments[1]["name"])
    assert book.read_bytes() == before


def test_renaming_one_of_two_equal_codes_leaves_the_questions_for_the_instructor(book):
    """The files themselves may hold a code twice. Nobody knows which outcome its questions meant."""
    first, second = view(book)["clos"][:2]
    wb = load_workbook(book)
    wb["Outcomes"].cell(second["row"], 1).value = first["code"]
    for n in range(2, 5):
        wb["Questions"].cell(n, 5).value, wb["Questions"].cell(n, 8).value = first["code"], "yes"
    wb.save(book)
    change(book, "clos", second["row"], "code", "9.9")
    assert list(outcomes(book).values())[:3] == [(first["code"], False)] * 3


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such modes")
def test_an_edit_keeps_who_may_read_the_file(book):
    book.chmod(0o644)
    change(book, "course", 0, "title", "New title")
    assert book.stat().st_mode & 0o777 == 0o644


def test_an_outcome_measured_elsewhere_is_marked_as_soon_as_it_is_chosen(book):
    q = find(book, "questions", "item", "midterm_q1")
    assert not q["odd"]
    change(book, "questions", q["row"], "outcome", "2.3")  # the specification measures it by the final exam only
    assert find(book, "questions", "item", "midterm_q1")["odd"]
    assert [q["item"] for q in view(book)["questions"] if q["odd"]] == ["midterm_q1"]


def test_a_renamed_assessment_keeps_its_place_in_the_measured_by_column(book):
    row = find(book, "assessments", "name", "Midterm exam")["row"]
    change(book, "assessments", row, "name", "First exam")
    assert find(book, "clos", "code", "1.1")["measured"] == "Quizzes; First exam; Final exam"
    assert not any(q["odd"] for q in view(book)["questions"])


def test_nothing_is_marked_when_the_specification_is_unclear(book):
    remove(book, "assessments", find(book, "assessments", "name", "Final exam")["row"])
    wb = load_workbook(book)
    wb["Outcomes"]["G2"] = "Some exam"  # a name typed in Excel that no assessment has
    wb["Outcomes"]["G3"] = None
    wb.save(book)
    change(book, "assessments", 2, "weight", "20")
    assert not any(q["odd"] for q in view(book)["questions"] if q["outcome"] in ("1.1", "1.2", "2.3"))
