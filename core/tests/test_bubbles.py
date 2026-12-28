"""The sheet of bubbles: what is printed is what is read, and what is not clear is asked."""

import random
import shutil
import time
from fractions import Fraction

import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image, ImageDraw, ImageFilter

from mateen import sheets
from mateen.app import App
from mateen.bubbles import ROUND, Form, NoSheet, draw, form_of, print_sheet, read

FORM = Form(12, 4, 9, "ar")
KEY = [0, 1, 2, 3] * 3


def paper(number: str, answers: list, form: Form = FORM, dots: int = 8, grey: int = 40) -> Image.Image:
    """answers: a place, None, or several places."""
    page = draw(form, dots)
    pen, r = ImageDraw.Draw(page), ROUND / 2 * dots * 0.95
    places = [line[int(d)] for line, d in zip(form.number, number, strict=True) if d.isdigit()]
    for line, a in zip(form.answers, answers, strict=True):
        places += [line[n] for n in ([] if a is None else a if isinstance(a, tuple) else (a,))]
    for x, y in places:
        pen.ellipse([x * dots - r, y * dots - r, x * dots + r, y * dots + r], fill=grey)
    return page


def photo(page: Image.Image, turn: float = 4) -> Image.Image:
    """On a dark desk, turned, a little out of focus."""
    desk = Image.new("L", (int(page.width * 1.3), int(page.height * 1.3)), 70)
    desk.paste(page.point(lambda v: 20 + v * 0.7), (int(page.width * 0.15), int(page.height * 0.15)))
    return desk.rotate(turn, Image.BICUBIC, fillcolor=70).filter(ImageFilter.GaussianBlur(1.5))


@pytest.mark.parametrize("language", ["ar", "en"])
@pytest.mark.parametrize(("questions", "options", "digits"), [(1, 2, 7), (20, 5, 9), (60, 4, 10)])
def test_what_was_filled_is_what_is_read(questions, options, digits, language):
    form, r = Form(questions, options, digits, language), random.Random(questions)
    number = "".join(r.choice("0123456789") for _ in range(digits))
    answers = [r.randrange(options) for _ in range(questions)]
    found = read(photo(paper(number, answers, form)))
    assert (found.form, found.number, found.answers) == (form, number, answers)


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_a_photo_may_be_turned(turn):
    found = read(photo(paper("441234567", KEY)).rotate(turn, expand=True))
    assert found.number == "441234567" and found.answers == KEY


def test_what_is_not_clear_is_not_guessed():
    answers = [None, (0, 1), (0, 1, 2, 3), *KEY[3:]]
    found = read(photo(paper("44_234567", answers)))
    assert found.answers[:4] == [None, None, None, 3] and found.marks[:4] == ["empty", "unclear", "unclear", "clear"]
    assert found.number == "44_234567"


def test_a_light_pencil_is_read():
    assert read(photo(paper("441234567", KEY, grey=135))).answers == KEY


def test_every_strip_tells_its_own_sheet_and_a_damaged_one_none():
    for form in (Form(q, o, d, a) for q in (1, 32, 60) for o in (2, 3, 4, 5) for d in (7, 9, 10) for a in ("ar", "en")):
        assert form_of(form.bits) == form
        for n in range(len(form.bits)):
            assert form_of([bit ^ (n == k) for k, bit in enumerate(form.bits)]) is None
    with pytest.raises(ValueError):
        Form(61, 4)


def test_other_pictures_are_refused():
    cut = photo(paper("441234567", KEY)).crop((0, 0, 1500, 2500))
    for other in (Image.new("L", (900, 1200), 255), Image.effect_noise((900, 1200), 90), cut):
        with pytest.raises(NoSheet):
            read(other)


# --- A sitting


@pytest.fixture(scope="module")
def pictures(tmp_path_factory):
    made = tmp_path_factory.mktemp("sheets")
    photo(paper("441000000", KEY)).save(made / "key.png")
    photo(paper("441234567", KEY)).save(made / "a.png")
    photo(paper("441234568", [1, *KEY[1:]])).save(made / "b.png")
    photo(paper("44123456_", [None, (0, 1), *KEY[2:]])).save(made / "c.png")
    return made


@pytest.fixture
def folder(tmp_path, pictures):
    for path in pictures.iterdir():
        shutil.copy(path, tmp_path)
    return tmp_path


@pytest.fixture
def app(folder):
    app = App(engine="absent-engine", memory=folder / "home" / "settings.json")
    take(app, folder, "key", "a", "b", "c")
    yield app
    app._close()


def class_list(app, folder, *numbers) -> None:
    book = Workbook()
    for row in (("Name", "Student ID"), *(("x", n) for n in numbers or (441234567, 441234568, 441234569))):
        book.active.append(row)
    book.save(folder / "class.xlsx")
    app._ask = lambda kind: str(folder / "class.xlsx")
    app.pick("class")


def done(app) -> dict:
    end = time.monotonic() + 60
    while app.status()["sheets"]["progress"]:
        assert time.monotonic() < end
        time.sleep(0.01)
    return app.status()["sheets"]


def take(app, folder, *names) -> dict:
    app._ask = lambda kind: [str(folder / f"{n}.png") for n in names]
    app.pick("sheets")
    return done(app)


def seen(status) -> list:
    return [(p["name"], p["state"], p["number"], p["trouble"], p["ask"]) for p in status["papers"]]


def test_the_sheets_are_read_at_once_and_say_what_to_look_at(app):
    s = app.status()["sheets"]
    assert seen(s) == [
        ("key.png", "read", "441000000", "", 0), ("a.png", "read", "441234567", "", 0),
        ("b.png", "read", "441234568", "", 0), ("c.png", "read", "44123456_", "unclear", 2),
    ]  # fmt: skip
    assert s["form"] == {"questions": 12, "options": 4, "digits": 9, "language": "ar", "letters": ["أ", "ب", "ج", "د"]}
    assert s["key"] == [None] * 12 and s["papers"][1]["score"] == ""  # no key yet


def test_a_filled_sheet_gives_the_key_and_is_no_student(app, folder):
    class_list(app, folder)
    app.sheets_key_from(1)
    s = app.status()["sheets"]
    assert s["key"] == KEY and [p["state"] for p in s["papers"]] == ["key", "read", "read", "read"]
    assert [p["score"] for p in s["papers"]] == ["", "12", "11", "10"]
    assert app.sheets_approve_clear() == "" and [p["state"] for p in app.status()["sheets"]["papers"]] == ["key", "approved", "approved", "read"]
    assert app.sheets_approve(4, "441234569", [-1, 0, *KEY[2:]]) == ""
    ws = load_workbook(folder / "sheets.xlsx").active
    rows = list(ws.values)
    assert rows[0] == ("University number", *range(1, 13), "Total", "Picture")
    assert rows[1][:5] == ("Right answer", "أ", "ب", "ج", "د") and rows[2][:3] == ("Mark", 1, 1) and rows[2][13] == "=SUM(B3:M3)"
    assert rows[3][0] == "441234567" and rows[3][13] == "=SUMPRODUCT((B4:M4=B$2:M$2)*B$3:M$3)" and rows[3][14] == "a.png"
    assert rows[5][:4] == ("441234569", "-", "أ", "ج")
    app.sheets_key(1, 1)  # a mistake in the key, seen late: the file follows
    assert load_workbook(folder / "sheets.xlsx").active["B2"].value == "ب"


def test_nothing_is_approved_without_a_whole_key(app):
    assert app.sheets_approve(2, "441234567", KEY) == app.sheets_approve_clear() == "key"
    for n, right in enumerate(KEY[:-1], 1):
        app.sheets_key(n, right)
    assert app.sheets_approve(2, "441234567", KEY) == "key"
    app.sheets_key(12, KEY[-1])
    assert app.sheets_approve(2, "441234567", KEY) == ""


@pytest.mark.parametrize(
    ("number", "answers"),
    [("44123456", KEY), ("44123456x", KEY), ("441234567", KEY[1:]), ("441234567", [None, *KEY[1:]]), ("441234567", [4, *KEY[1:]]), ("441234567", ["1", *KEY[1:]])],
)
def test_what_the_instructor_left_open_is_not_approved(app, number, answers):
    app.sheets_key_from(1)
    assert app.sheets_approve(2, number, answers) == "value"


def test_one_number_belongs_to_one_sheet(app, folder):
    photo(paper("441234567", KEY)).save(folder / "again.png")
    class_list(app, folder)
    app.sheets_key_from(1)
    s = take(app, folder, "again")
    assert [p["trouble"] for p in s["papers"]] == ["", "twice", "", "unclear", "twice"]
    assert app.sheets_approve(3, "441234567", KEY) == "twice"
    app.sheets_approve_clear()
    assert [p["state"] for p in app.status()["sheets"]["papers"]] == ["key", "read", "approved", "read", "read"]


def test_numbers_are_looked_up_in_the_class_list(app, folder):
    book = Workbook()
    for row in (("الاسم", "الرقم الجامعي"), ("x", 441234567), ("y", "٤٤١٢٣٤٥٦٩")):
        book.active.append(row)
    book.save(folder / "list.xlsx")
    app._ask = lambda kind: str(folder / "list.xlsx")
    app.pick("class")
    s = app.status()["sheets"]
    assert s["class"] == {"name": "list.xlsx", "size": 2, "trouble": ""}
    assert [p["trouble"] for p in s["papers"]] == ["list", "", "list", "unclear"]
    app.sheets_key_from(1)
    assert app.status()["sheets"]["papers"][0]["trouble"] == ""
    assert app.sheets_approve(3, "441234568", KEY) == ""  # the instructor knows better than the list
    (folder / "bad.xlsx").write_bytes(b"no")
    app._ask = lambda kind: str(folder / "bad.xlsx")
    app.pick("class")
    assert app.status()["sheets"]["class"]["trouble"] and app.status()["sheets"]["class"]["name"] == "list.xlsx"


def test_other_files_and_other_sheets_are_told(app, folder):
    photo(paper("441234567", KEY[:8], Form(8, 4))).save(folder / "short.png")
    Image.new("L", (800, 1000), 255).save(folder / "white.png")
    (folder / "broken.png").write_bytes(b"no")
    (folder / "x.docx").write_bytes(b"no")
    app._ask = lambda kind: [str(folder / n) for n in ("short.png", "white.png", "broken.png", "x.docx")]
    app.pick("sheets")
    assert [p["state"] for p in done(app)["papers"][4:]] == ["other", "corners", "broken", "kind"]
    assert app.sheets_approve(5, "441234567", KEY) == "value"


def test_a_scanned_pdf_holds_many_sheets(app, folder):
    app.sheets_clear()
    pages = [paper(f"44123450{n}", KEY).convert("RGB") for n in range(3)]
    pages[0].save(folder / "scan.pdf", save_all=True, append_images=pages[1:], resolution=8 * 25.4)
    app._ask = lambda kind: [str(folder / "scan.pdf")]
    app.pick("sheets")
    assert [(p["name"], p["number"]) for p in done(app)["papers"]] == [(f"scan.pdf ({n + 1})", f"44123450{n}") for n in range(3)]


def test_the_sheet_for_the_printer(app, folder, monkeypatch):
    opened = []
    monkeypatch.setattr("mateen.app._open", opened.append)
    app._ask = lambda kind: str(folder)
    assert app.sheet_make(40, 4, 9, "ar") == "Answer sheet.pdf"
    assert app.sheet_make(40, 4, 9, "ar") == "Answer sheet 2.pdf" and opened[-1] == folder / "Answer sheet 2.pdf"
    assert app.sheet_make(99, 4, 9, "ar") == app.sheet_make("4", 4, 9, "ar") == ""
    app._ask = lambda kind: None
    assert app.sheet_make(40, 4, 9, "ar") == ""
    assert sheets.works()  # printed, seen again as a picture, and read


def test_the_page_sees_the_sheet_and_no_place(app, folder):
    seen = app.sheets_paper(4)
    assert seen["picture"].startswith("data:image/") and seen["marks"][:3] == ["empty", "unclear", "clear"]
    assert str(folder) not in repr(app.status()["sheets"]) and app.sheets_paper(99) is None


def test_a_changed_file_is_not_written_over(app, folder):
    app.sheets_key_from(1)
    app.sheets_approve(2, "441234567", KEY)
    (folder / "sheets.xlsx").write_bytes(b"the instructor's own work")
    assert app.sheets_approve(3, "441234568", KEY) == ""
    assert (folder / "sheets.xlsx").read_bytes() == b"the instructor's own work" and (folder / "sheets 2.xlsx").exists()
    (folder / "~$sheets 2.xlsx").write_bytes(b"")
    before = app.status()["sheets"]
    assert app.sheets_approve(4, "441234569", KEY) == app.sheets_key(1, 3) == app.sheets_mark("2") == "locked"
    assert app.status()["sheets"] == before


def test_the_mark_of_a_question(app, folder):
    assert app.sheets_mark("٠٫٥") == "" and app.sheets_mark("0") == app.sheets_mark("x") == "value"
    class_list(app, folder)
    app.sheets_key_from(1)
    app.sheets_approve_clear()
    s = app.status()["sheets"]
    assert s["mark"] == "0.5" and [p["score"] for p in s["papers"][:3]] == ["", "6", "5.5"]
    assert load_workbook(folder / "sheets.xlsx").active["B3"].value == 0.5
    assert app._sheets.mark == Fraction(1, 2)


def test_each_question_has_its_own_mark(app, folder):
    class_list(app, folder)
    app.sheets_key_from(1)
    assert app.status()["sheets"]["marks"] == ["1"] * 12 and app.status()["sheets"]["total"] == "12"
    app.sheets_approve_clear()
    b = next(p for p in app._sheets.papers if p.path.name == "b.png")
    wrong = next(n for n, (a, k) in enumerate(zip(b.answers, KEY, strict=True), 1) if a != k)
    assert app.sheets_mark("2.5", wrong) == ""
    s = app.status()["sheets"]
    assert s["marks"][wrong - 1] == "2.5" and s["mark"] == "" and s["total"] == "13.5"
    assert [p["score"] for p in s["papers"][1:3]] == ["13.5", "11"]
    ws = load_workbook(folder / "sheets.xlsx").active
    assert ws.cell(3, wrong + 1).value == 2.5 and ws.cell(3, wrong % 12 + 2).value == 1
    for text, question in (("0", 1), ("x", 1), ("2", 0), ("2", 13), ("2", True), ("2", "1")):
        assert app.sheets_mark(text, question) == "value"
    assert app.sheets_mark("2") == "" and app.status()["sheets"]["marks"] == ["2"] * 12  # one for all again
    app.sheets_mark("3", 1)
    app.sheets_clear()
    assert take(app, folder, "a")["marks"] == ["2"] * 12  # the next exam begins with the same mark for all


def test_marks_stay_when_the_file_is_open(app, folder):
    app.sheets_key_from(1)
    app.sheets_approve(2, "441234567", KEY)
    (folder / "~$sheets.xlsx").write_bytes(b"")
    before = app.status()["sheets"]
    assert app.sheets_mark("2", 3) == app.sheets_mark("2") == "locked" and app.status()["sheets"] == before


def test_all_at_once_only_with_the_class_list(app, folder):
    """A number read wrong would give the marks to someone else, and nobody would look."""
    app.sheets_key_from(1)
    assert app.sheets_approve_clear() == "class" and not (folder / "sheets.xlsx").exists()
    assert app.sheets_approve(2, "441234567", KEY) == ""  # seen by the instructor
    class_list(app, folder, 441234567)
    assert app.sheets_approve_clear() == "" and [p["state"] for p in app.status()["sheets"]["papers"]] == ["key", "approved", "read", "read"]


def test_the_printed_sheet_is_one_small_page(tmp_path):
    print_sheet(Form(60, 5), tmp_path / "s.pdf")
    assert 10_000 < (tmp_path / "s.pdf").stat().st_size < 200_000


def test_a_sheet_photographed_twice_is_dropped(app, folder):
    photo(paper("441234567", KEY)).save(folder / "again.png")
    class_list(app, folder)
    app.sheets_key_from(1)
    take(app, folder, "again")
    assert app.sheets_drop(5) == "" and app.sheets_drop(5) == "value"
    app.sheets_approve_clear()
    assert app.sheets_drop(2) == "" and [r[0].value for r in load_workbook(folder / "sheets.xlsx").active.iter_rows(min_row=4)] == ["441234568"]
    assert (folder / "again.png").exists() and (folder / "a.png").exists()


def test_the_sheet_is_seen_before_it_is_printed(app):
    small = app.sheet_look(20, 4, 9, "ar")
    assert small.startswith("data:image/png;base64,") and small != app.sheet_look(20, 5, 9, "ar")
    assert app.sheet_look(99, 4, 9, "ar") == "" and app.sheet_look("20", 4, 9, "ar") == ""


def test_the_place_that_is_not_clear_is_seen_large(app):
    s = app.status()["sheets"]
    n = next(p["id"] for p in s["papers"] if p["name"] == "c.png")
    paper = app.sheets_paper(n)
    assert paper["unclear"] == [n for n, a in enumerate(paper["answers"], 1) if a is None]
    one, two, number = app.sheets_crop(n, 1), app.sheets_crop(n, 2), app.sheets_crop(n, 0)
    assert len({one["picture"], two["picture"], number["picture"]}) == 3 and one["picture"].startswith("data:image/")
    x, y, wide, high = one["place"]  # shares of the page, to mark it on the small picture
    assert 0 < x < x + wide < 1 and 0 < y < y + high < 1
    assert app.sheets_crop(n, 99) is None and app.sheets_crop(99, 1) is None and app.sheets_crop(n, "1") is None
