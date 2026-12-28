import json
import threading
from dataclasses import replace

import pytest
from conftest import GOLDEN_ROWS
from openpyxl import load_workbook

from mateen.assessment import evaluate
from mateen.drafts import Row, decide, facts, fingerprint, places, read_drafts, suggest, view_drafts, write_drafts
from mateen.inputs import load_course, load_grades
from mateen.model import InputError


@pytest.fixture
def case(files):
    def _case(rows=GOLDEN_ROWS):
        files.write_grades(rows)
        course = load_course(files.course)
        return course, evaluate(course, load_grades(files.grades, course)[0])

    return _case


def answer(place, attempt=0, **changes):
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
        "next_step text"
    )
    assert clo.question == "question text"


def test_the_model_is_not_told_the_results(case):
    found = {p.name: p.prompt for p in places(*case())}
    assert "Explain core structures" in found["CLO 1.1"]
    assert not any(w in p for p in found.values() for w in ("60.0", "75.0", "not met", '"result"'))


def test_course_wide_places_see_only_the_missed_outcomes(case):
    found = {p.name: p.prompt for p in places(*case())}
    for name in ("Recommendations", "Improvement plan"):
        assert "Explain core structures" in found[name] and "Choose a structure" not in found[name]


def test_outcome_with_nobody_counted(case):
    clo = next(p for p in places(*case([["S1", "withdrawn"]])) if p.name == "CLO 1.1")
    assert clo.lead == "No student was counted for this outcome, so it was not measured."


def test_grades_comment_needs_no_model(case):
    def model(place, attempt):
        assert place.name != "Comment on Student Grades"
        return answer(place)

    rows, _ = suggest(places(*case()), model)
    assert rows[0].text == "4 of 6 students completed the course: 4 passed and 0 failed."


def test_recommendations_name_the_missed_outcomes(case):
    rows, _ = suggest(places(*case()), answer)
    text = next(r.text for r in rows if r.place == "Recommendations")
    assert text == "Outcomes that missed their target: 1.1. next_step text"


# All but the first came from real model runs where they were false or unsupported.
@pytest.mark.parametrize(
    "claim",
    [
        "Add practice for the 42% who need it.",
        "The majority of students failed to select the right structure.",
        "Many students struggled with theory.",
        "The course failed to meet the target for all learning outcomes.",
        "Redesign the course, as all technical outcomes were not met.",
        "Add simulations, as assessments indicate a consistent failure across the board.",
        "Add labs to address the unmet outcomes.",
        "Add independent work to address the lack of student autonomy.",
    ],
)
def test_claims_about_results_are_retried_then_dropped(case, claim):
    attempts = []

    def model(place, attempt):
        if place.name != "CLO 1.1":
            return answer(place)
        attempts.append(attempt)
        return answer(place, next_step=claim)

    rows, dropped = suggest(places(*case()), model)
    assert attempts == [0, 1] and dropped == ["CLO 1.1"]
    assert "CLO 1.1" not in [r.place for r in rows]


def test_a_good_second_answer_is_used(case):
    def model(place, attempt):
        return answer(place, next_step="Add a worked example." if attempt else "Reach 90%.")

    rows, dropped = suggest(places(*case()), model)
    assert dropped == [] and rows[1].text.endswith("Add a worked example.")


def test_broken_answer_is_dropped(case):
    _, dropped = suggest(places(*case()), lambda p, attempt: None)
    assert dropped == ["CLO 1.1", "CLO 2.1", "Recommendations", "Improvement plan for CLO 1.1"]


def test_empty_answer_is_dropped(case):
    _, dropped = suggest(places(*case()), lambda p, attempt: answer(p, next_step="  "))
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
        Row("Improvement plan", "CLO 1.1: recommendation text", "actions text", "support text"),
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


def test_a_refused_word_is_named_in_the_second_request(case):
    """"Network failure" is the subject of a course, not a claim, but the same request brings the same word back."""
    asked = []

    def model(place, attempt):
        if place.name == "CLO 1.1":
            asked.append(place.prompt)
            return answer(place, next_step="Use fault scenarios." if attempt else "Use network failure scenarios.")
        return answer(place)

    _, dropped = suggest(places(*case()), model)
    assert dropped == [] and "failure" not in asked[0]
    assert asked[1].endswith("Do not use these words: failure.")


def test_every_missed_outcome_gets_its_own_plan(case):
    course, results = case([["S1", None, 0, 0, 0, 0], ["S2", None, 20, 20, 30, 30], ["S3", None, 0, 0, 0, 0]])
    plans = [p for p in places(course, results) if p.name == "Improvement plan"]
    assert [p.lead for p in plans] == ["CLO 1.1:", "CLO 2.1:"]
    assert "Explain core structures" in plans[0].prompt and "Choose a structure" not in plans[0].prompt
    rows, dropped = suggest(places(course, results), lambda p, n: None if p is plans[1] or p.lead == "CLO 2.1:" else answer(p))
    assert rows[-1].text == "CLO 1.1: recommendation text" and dropped == ["Improvement plan for CLO 2.1"]


@pytest.fixture
def arabic(case):
    course, results = case()
    clos = tuple(replace(c, text="يوضح المفاهيم الأساسية للإدارة") for c in course.clos)
    texts = {c.code: c for c in clos}
    results = replace(results, clos=tuple(replace(r, clo=texts[r.clo.code]) for r in results.clos))
    return replace(course, title="مبادئ الإدارة", clos=clos), results


def test_an_arabic_course_gets_arabic(arabic):
    found = {p.name: p for p in places(*arabic)}
    assert all(p.arabic for p in found.values())
    assert found["Comment on Student Grades"].lead == "أكمل المقرر 4 من أصل 6: نجح 4 ورسب 0."
    assert found["CLO 1.1"].lead == "حقق هذا الناتج 3 من أصل 5 من الطلاب المحسوبين (60.0%)؛ المستهدف 75.0%، فلم يتحقق."
    assert found["Recommendations"].lead == "النواتج التي لم تبلغ المستهدف: 1.1."
    assert found["Improvement plan"].lead == "الناتج 1.1:"


@pytest.mark.parametrize("claim", ["أضف تدريبًا لأن معظم الطلاب لم يفهموا.", "عالج ضعف الطلاب في التحليل.", "كرر الشرح لأن الناتج لم يتحقق.",
                                   "أضف حالة لرفع النسبة.", "بسبب تدني الأداء أضف تمارين.", "أضف ٣ تمارين."])  # fmt: skip
def test_arabic_claims_are_refused(arabic, claim):
    _, dropped = suggest(places(*arabic), lambda p, n: answer(p, next_step=claim))
    assert "CLO 1.1" in dropped


@pytest.mark.parametrize("text", ["أضف حالة عن نقاط القوة والضعف.", "أضف تمرينًا على قياس الأهداف."])
def test_arabic_subject_words_are_not_claims(arabic, text):
    assert suggest(places(*arabic), lambda p, n: answer(p, next_step=text))[1] == []


def test_places_are_asked_side_by_side_and_stay_in_order(case):
    found = places(*case())
    together = threading.Barrier(4, timeout=5)  # the four places with a request

    def model(place, attempt):
        together.wait()
        return answer(place)

    rows, dropped = suggest(found, model)
    assert [r.place for r in rows] == [p.name for p in found] and dropped == []


def test_the_computed_sentence_stays_apart_from_the_suggestion(tmp_path):
    path = tmp_path / "drafts.xlsx"
    write_drafts(path, [Row("CLO 1.1", "8 of 13 students. Add a lab.", "", "", "", "8 of 13 students.")], "mark", "model")
    seen = view_drafts(path)[0]
    assert (seen["lead"], seen["text"]) == ("8 of 13 students.", "Add a lab.")
    decide(path, 2, "accept", "Add two labs.", "", "")
    assert load_workbook(path).worksheets[0]["C2"].value == "8 of 13 students. Add two labs."
    assert view_drafts(path)[0]["text"] == "Add two labs."
    decide(path, 2, "accept", "", "", "")  # the computed sentence alone is a whole text
    assert load_workbook(path).worksheets[0]["C2"].value == "8 of 13 students."


def test_a_text_written_again_in_excel_has_no_sentence_apart(tmp_path):
    path = tmp_path / "drafts.xlsx"
    write_drafts(path, [Row("CLO 1.1", "My own words.", "", "", "", "8 of 13 students.")], "mark", "model")
    seen = view_drafts(path)[0]
    assert (seen["lead"], seen["text"]) == ("", "My own words.")
    decide(path, 2, "accept", "My other words.", "", "")
    assert load_workbook(path).worksheets[0]["C2"].value == "My other words."
