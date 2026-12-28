"""Two versions of one exam: the same questions in another order, and each sheet marked by its own. All students are invented."""

# ruff: noqa: F811

import json
import os
import random
from fractions import Fraction

import pytest
from docx import Document
from openpyxl import load_workbook
from test_bubbles import KEY, class_list, done, paper, photo
from test_transfer import MIDTERM, app, fill_exam, folder, pictures  # noqa: F401

import mateen.questions as q
from mateen.app import App
from mateen.bubbles import Form, draw, print_sheet, read
from mateen.sheets import _page
from mateen.versions import Version, Versions, second
from mateen.writer import Written


@pytest.mark.parametrize("tag", [1, 1023, 1024 + 1, 1024 + 1023, 1024 + 682])
def test_a_sheet_tells_its_exam_and_its_version(tag):
    form = Form(12, 4, 9, "ar", tag)
    found = read(photo(paper("441234567", KEY, form)))
    assert found.form == form and found.answers == KEY and found.number == "441234567"
    assert (form.code, form.second) == (tag % 1024, tag >= 1024)


def test_a_sheet_printed_before_has_no_tag():
    """Also with a small mark of a pen where the tag would be."""
    page = paper("441234567", KEY)
    assert read(photo(page)).form.tag == 0
    page.paste(0, (int(150 * 8), int(12.4 * 8), int(153.5 * 8), int(15.6 * 8)))
    assert read(photo(page)).form.tag == 0


def test_a_tag_that_does_not_exist():
    for tag in (-1, 1024, 2048):
        with pytest.raises(ValueError):
            Form(12, 4, 9, "ar", tag)


def test_the_second_version_gives_nobody_the_answer_of_a_neighbour():
    chance = random.Random(3)
    for size in (2, 5, 12, 60):
        key = [chance.randrange(4) for _ in range(size)]
        order, turned = second(key, ["choice"] * size, [False] * size, 4, chance)
        assert sorted(order) == list(range(size)) and all(sorted(t) == [0, 1, 2, 3] for t in turned)
        v = Version(1, 4, key, [Fraction(1)] * size, order, turned)
        theirs = v.to_second(key)
        assert v.to_first(theirs) == key and v.to_first([None, *theirs[1:]])[order[0]] is None and v.to_first([-1, *theirs[1:]])[order[0]] == -1
        assert not [p for p in range(size) if order[p] == p]
        assert sum(a == b for a, b in zip(theirs, key, strict=True)) <= size * 0.1


def test_parts_stay_together_and_some_options_keep_their_order():
    order, turned = second([0, 1, 2, 0, 1, 1], ["choice"] * 3 + ["judge"] * 3, [False, True, False, False, False, False], 4, random.Random(1))
    assert set(order[:3]) == {0, 1, 2} and turned[order.index(1)] == [0, 1, 2, 3] and turned[3:] == [[0, 1, 2, 3]] * 3


@pytest.mark.parametrize(("options", "fixed"), [
    (["1", "2", "3", "All of the above"], True), (["a", "b", "None of these", "d"], True), (["a", "b", "Both A and B", "d"], True),
    (["س", "ص", "ع", "جميع ما سبق"], True), (["س", "ص", "ع", "كل ما ذكر"], True), (["س", "ص", "أ و ب", "ع"], True), (["س", "ص", "لا شيء مما سبق", "ع"], True),
    (["LEFT JOIN", "All rows of both tables", "A nonclustered index", "None"], False), (["كل الصفوف", "المفتاح الأساسي", "الفهرس", "العلاقة"], False),
])  # fmt: skip
def test_options_that_speak_of_the_others_are_not_moved(options, fixed):
    assert q._speaks_of_others(options) is fixed


def test_the_keys_stay_after_a_restart_and_after_the_next_exam(tmp_path):
    place = tmp_path / "home" / "versions.json"
    kept = Versions(place)
    made = [kept.add(4, [0, 1], [Fraction(1), Fraction(5, 2)], [1, 0], [[1, 0, 2, 3], [0, 1, 2, 3]]) for _ in range(3)]
    assert len({v.code for v in made}) == 3 and Versions(place).get(made[1].code) == made[1] and Versions(place).get(0) is None
    if os.name != "nt":
        assert place.stat().st_mode & 0o777 == 0o600
    for _ in range(60):
        last = kept.add(4, [0], [Fraction(1)], [0], [[0, 1, 2, 3]])
    assert len(json.loads(place.read_text())) == 50 and Versions(place).get(made[0].code) is None and Versions(place).get(last.code) == last
    place.write_text("{broken")
    assert Versions(place).get(last.code) is None


# --- The whole way


def texts(path) -> str:
    return "\n".join(p.text for p in Document(path).paragraphs)


def make_versions(app):
    fill_exam(app, outcome="1.1")
    assert app.exam_save(9, True) == ""
    return app._exam.saved


def filled(folder, saved, name: str, number: str, wrong: tuple[int, ...] = ()) -> str:
    """A sheet as a student fills it, from the printed files alone. wrong: places on that paper."""
    form, right = read(_page(saved["sheet" + name], 0)).form, read(_page(saved["sheetkey" + name], 0)).answers
    answers = [(a + 1) % 4 if p in wrong else a for p, a in enumerate(right)]
    photo(paper(number, answers, form)).save(folder / f"{number}.png")
    return str(folder / f"{number}.png")


def test_the_files_of_two_versions(app):
    saved = make_versions(app)
    assert list(saved) == ["paper", "paperb", "key", "keyb", "sheet", "sheetb", "sheetkey", "sheetkeyb"]
    one, two = texts(saved["paper"]), texts(saved["paperb"])
    assert one != two and sorted(line for line in one.split("\n") if line.startswith("option")) == sorted(line for line in two.split("\n") if line.startswith("option"))
    assert "(A)" in one.split("\n")[0] and "(B)" in two.split("\n")[0] and "(B)" in texts(saved["keyb"]).split("\n")[0]
    # the key of the second paper names the option that its bubble key fills
    right = read(_page(saved["sheetkeyb"], 0)).answers
    lines = [line for line in texts(saved["keyb"]).split("\n") if line.startswith("Answer: ")]
    assert [line[len("Answer: ")] for line in lines[: len(right)]] == ["ABCD"[a] for a in right]


def test_each_sheet_is_marked_by_its_own_version(app, folder):
    saved = make_versions(app)
    app._ask = lambda kind: [filled(folder, saved, "", "441234567"), filled(folder, saved, "b", "441234568"), filled(folder, saved, "b", "441234569", (0, 3))]
    app.pick("sheets")
    s = done(app)
    assert [(p["version"], p["score"]) for p in s["papers"]] == [("A", "12"), ("B", "12"), ("B", "10")]
    assert s["key"] == [i.right for i in app._exam.printed[:12]] and not s["offer"]
    b = app.sheets_paper(3)  # as the paper in the picture is, not as the first version is
    assert b["answers"] == read(photo(paper("441234569", b["answers"], app._sheets.papers[2].found.form))).answers
    assert sum(a == k for a, k in zip(b["answers"], b["key"], strict=True)) == 10 and b["answers"][0] != b["key"][0]
    # the instructor corrects the first line of that paper
    assert app.sheets_approve(3, "441234569", [b["key"][0], *b["answers"][1:]]) == ""
    assert next(p for p in app.status()["sheets"]["papers"] if p["id"] == 3)["score"] == "11"
    class_list(app, folder)
    assert app.sheets_approve_clear() == ""
    ws = load_workbook(app._sheets.saved).active
    assert [ws.cell(1, 16).value, *(ws.cell(r, 16).value for r in (4, 5, 6))] == ["Version", "A", "B", "B"]
    assert [ws.cell(5, c).value for c in range(2, 14)] == [ws.cell(2, c).value for c in range(2, 14)]


def test_the_key_is_there_when_another_exam_was_begun(app, folder):
    saved = dict(make_versions(app))
    path = filled(folder, saved, "b", "441234568")
    app.exam_clear()
    again = App(engine="absent-engine", memory=folder / "home" / "settings.json")
    again._ask = lambda kind: [path]
    again.pick("sheets")
    assert done(again)["papers"][0]["score"] == "12"
    again._close()


def test_a_sheet_of_another_exam_or_another_computer(app, folder):
    saved = dict(make_versions(app))
    mine = filled(folder, saved, "", "441234567")
    app.exam_save(9, True)
    later = filled(folder, app._exam.saved, "b", "441234568")
    code = next(n for n in range(1, 1024) if not app._sheets.versions(n))
    photo(paper("441234569", KEY, Form(12, 4, 9, "en", code))).save(folder / "far.png")
    app._ask = lambda kind: [str(folder / "far.png"), mine, later]
    app.pick("sheets")
    assert [p["state"] for p in done(app)["papers"]] == ["unknown", "read", "other"]


def test_marks_of_both_versions_go_to_the_right_questions(app, folder):
    saved = make_versions(app)
    essay = next(i for i in app._exam.items if i.kind == "essay")
    app._exam.drop(essay.id)
    assert app.exam_save(9, True) == "" and app.exam_to_course(MIDTERM) == ""
    saved = app._exam.saved
    path = filled(folder, saved, "b", "441234568", (4,))
    app._ask = lambda kind: [path]
    app.pick("sheets")
    done(app)
    v = app._sheets.version
    b = app.sheets_paper(1)
    assert app.sheets_approve(1, "441234568", b["answers"]) == ""
    marks = app._sheets.results()["441234568"]
    assert [n for n, m in enumerate(marks) if not m] == [v.order[4]]


def test_versions_need_two_questions_for_the_sheet(app):
    fill_exam(app)
    assert app.status()["exam"]["two"]
    app._exam.items = [q._item(1, Written("essay", "Explain power.", "", points=["One"], source="Fact."))]
    app._exam.approve(1, "Explain power.", [], None, "", ["One"], "1")
    assert app.exam_save(0, True) == "value" and not app.status()["exam"]["two"]


def test_versions_without_a_bubble_sheet(app):
    fill_exam(app)
    assert app.exam_save(0, True) == "" and list(app._exam.saved) == ["paper", "paperb", "key", "keyb"]


def test_nothing_is_made_when_the_keys_cannot_be_kept(app, folder, monkeypatch):
    fill_exam(app)

    def full(*about):
        raise OSError

    monkeypatch.setattr(app._exam.versions, "add", full)
    assert app.exam_save(9, True) == "locked" and not app._exam.saved


def test_the_letter_of_the_version_is_printed(tmp_path):
    plain, one, two = (draw(Form(12, 4, 9, "ar", tag)).crop((1620, 220, 1760, 340)) for tag in (0, 5, 1024 + 5))
    assert min(plain.tobytes()) == 255 and min(one.tobytes()) == 0 and one.tobytes() != two.tobytes()
    print_sheet(Form(12, 4, 9, "ar", 1024 + 5), tmp_path / "s.pdf")
    assert read(_page(tmp_path / "s.pdf", 0)).form.second


def test_a_strange_sheet_can_be_looked_at(app, folder):
    """Also when it has more or fewer questions than the exam."""
    saved = dict(make_versions(app))
    mine = filled(folder, saved, "", "441234567")
    photo(paper("441234569", KEY[:5], Form(5, 4, 9, "en", 1024 + 9))).save(folder / "far.png")
    app._ask = lambda kind: [mine, str(folder / "far.png")]
    app.pick("sheets")
    assert [p["state"] for p in done(app)["papers"]] == ["read", "other"]
    assert app.sheets_paper(2)["picture"] and app.sheets_paper(2)["answers"] == KEY[:5]


def test_the_key_of_another_exam_is_not_offered_to_these_sheets(app, folder):
    saved = dict(make_versions(app))
    path = filled(folder, saved, "b", "441234568")
    for i in app._exam.printed:
        i.right = (i.right + 1) % 4 if i.options else i.right  # as if another exam of the same size was printed since
    app._ask = lambda kind: [path]
    app.pick("sheets")
    assert not done(app)["offer"] and app.sheets_from_exam() == "value"
