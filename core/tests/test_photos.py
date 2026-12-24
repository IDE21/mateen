"""Printed mark boxes, and marks read back from photos of them."""

from fractions import Fraction

import cv2
import numpy as np
import pytest
from docx import Document
from openpyxl import load_workbook

from mateen import photos
from mateen.cli import main
from mateen.inputs import load_course, load_grades, photo_papers
from mateen.model import InputError

PEOPLE = [("KAAAA", "طالب أول"), ("KBBBB", "طالبة ثانية"), ("KCCCC", "طالب ثالث")]
MARKS = {"KAAAA": [18, 17.5, 35.5], "KBBBB": [0, 20, 20], "KCCCC": [7, 6, 13]}


class Reader:
    """Stands in for the trained file: answers by the grey level painted into each cell."""

    name, digest = "reader.onnx", "0" * 64

    def read(self, cells, digits, tops):
        assert digits == "arabic"
        values = [round((float(np.median(c)) - 60) / 4 * 2) / 2 for c in cells]
        return [Fraction(v) if 0 <= v <= t else None for v, t in zip(values, tops, strict=True)]


def paint(image, marks):
    """Fill the mark cells so the stand-in reader can answer. None leaves the paper white."""
    out = image.copy()
    for i, m in enumerate(marks):
        if m is not None:
            x = photos.SIDE + i * photos.CELL
            out[photos.HEAD + 12 : photos.HEIGHT - 12, x + 12 : x + photos.CELL - 12] = 60 + 4 * m
    return out


def page(images, tilt=0.0, turn=0):
    """A photo of slips on a grey desk."""
    w = max(i.shape[1] for i in images) + 160
    sheet = np.full((sum(i.shape[0] + 90 for i in images) + 90, w, 3), 245, np.uint8)
    y = 90
    for i in images:
        sheet[y : y + i.shape[0], 80 : 80 + i.shape[1]] = i
        y += i.shape[0] + 90
    m = cv2.getRotationMatrix2D((w / 2, sheet.shape[0] / 2), tilt, 0.9)
    sheet = cv2.warpAffine(sheet, m, (w, sheet.shape[0]), borderValue=(120, 120, 120))
    return np.rot90(sheet, turn).copy()


@pytest.fixture
def course(files):
    return load_course(files.course)


@pytest.fixture
def entry(files):
    """An entry sheet with codes, names and the midterm total, but no midterm marks."""
    header = ["student_key", "name", "status", "m1", "m2", "mid total", "f1", "f2"]
    files.write_grades(
        [[k, n, None, None, None, MARKS[k][2], 30, 30] for k, n in PEOPLE], header=header
    )
    return files.grades


@pytest.fixture
def shoot(course, tmp_path):
    folder = tmp_path / "photos"
    folder.mkdir()

    def _shoot(name, *papers, **kw):
        slips = [paint(photos.draw_box(course, "mid", k), m) for k, m in papers]
        cv2.imwrite(str(folder / name), page(slips, **kw))
        return folder

    return _shoot


def run(entry, course, folder, tmp_path, name="read.xlsx"):
    out = tmp_path / name
    notes = photos.read_photos(entry, course, "mid", folder, Reader(), "arabic", out)
    return out, notes


def marks_in(path):
    ws = load_workbook(path)["Grades"]
    at = {c.value: c.column for c in ws[1]}
    return {
        ws.cell(r, 1).value: [ws.cell(r, at[h]).value for h in ("m1", "m2")]
        for r in range(2, ws.max_row + 1)
    }


def confirm(path):
    wb = load_workbook(path)
    ws = wb["Photos"]
    for r in range(2, ws.max_row + 1):
        ws.cell(r, photos.CHECKED).value = "yes"
    wb.save(path)


def test_box_carries_the_code_and_not_the_name(entry, course, tmp_path):
    out = tmp_path / "boxes.docx"
    photos.write_boxes(out, entry, course, "mid")
    doc = Document(out)
    assert len(doc.inline_shapes) == 3
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "KAAAA" in text and "طالب أول" in text
    [(key, _)] = photos.find_boxes(page([photos.draw_box(course, "mid", "KAAAA")]), course, "mid")[0]
    assert key == "KAAAA"


@pytest.mark.parametrize("tilt, turn", [(0, 0), (4, 0), (-4, 0), (2, 1), (0, 2), (-3, 3)])
def test_marks_reach_the_right_student_however_the_photo_is_held(entry, course, shoot, tmp_path, tilt, turn):
    folder = shoot("a.png", *MARKS.items(), tilt=tilt, turn=turn)
    out, _ = run(entry, course, folder, tmp_path)
    assert marks_in(out) == {k: v[:2] for k, v in MARKS.items()}


def test_build_waits_until_every_paper_is_checked(files, entry, course, shoot, tmp_path):
    out, _ = run(entry, course, shoot("a.png", *MARKS.items()), tmp_path)
    with pytest.raises(InputError, match="Photos!") as e:
        load_grades(out, course)
    assert len(e.value.problems) == 3
    confirm(out)
    assert len(load_grades(out, course)[0]) == 3
    assert main(["build", str(files.course), str(out), "--out", str(tmp_path / "o")]) == 0
    assert '"reader.onnx"' in (tmp_path / "o" / "audit.json").read_text()


def test_unread_mark_stays_empty_and_comes_first(entry, course, shoot, tmp_path):
    papers = {**MARKS, "KCCCC": [None, 6, 13]}
    out, _ = run(entry, course, shoot("a.png", *papers.items()), tmp_path)
    assert marks_in(out)["KCCCC"] == [None, 6]
    ws = load_workbook(out)["Photos"]
    assert ws["A2"].value == "KCCCC" and "Q1" in ws.cell(2, photos.ISSUE).value


def test_marks_that_miss_the_sheet_total_come_first(entry, course, shoot, tmp_path):
    papers = {**MARKS, "KBBBB": [1, 20, 21]}  # the paper agrees with itself, the grade sheet says 20
    out, _ = run(entry, course, shoot("a.png", *papers.items()), tmp_path)
    ws = load_workbook(out)["Photos"]
    assert ws["A2"].value == "KBBBB" and "20" in ws.cell(2, photos.ISSUE).value
    confirm(out)
    with pytest.raises(InputError, match="add up to 21 but the total says 20"):
        load_grades(out, course)


def test_missing_papers_are_named_by_code_only(entry, course, shoot, tmp_path):
    _, notes = run(entry, course, shoot("a.png", ("KAAAA", MARKS["KAAAA"])), tmp_path)
    text = " ".join(notes)
    assert "KBBBB" in text and "KCCCC" in text and "طالب" not in text


def test_two_photos_of_one_paper(entry, course, shoot, tmp_path):
    shoot("a.png", *MARKS.items())
    folder = shoot("b.png", ("KAAAA", MARKS["KAAAA"]), ("KBBBB", [1, 19, 20]))
    out, notes = run(entry, course, folder, tmp_path)
    assert marks_in(out)["KAAAA"] == [18, 17.5]  # same reading twice is fine
    assert marks_in(out)["KBBBB"] == [None, None] and any("KBBBB" in n for n in notes)


def test_typed_marks_are_kept(entry, course, shoot, tmp_path):
    wb = load_workbook(entry)
    wb["Grades"]["D2"] = 19
    wb.save(entry)
    out, _ = run(entry, course, shoot("a.png", *MARKS.items()), tmp_path)
    assert marks_in(out)["KAAAA"] == [19, 17.5]
    first = load_workbook(out)["Photos"]
    assert first["A2"].value == "KAAAA" and "typed" in first.cell(2, photos.ISSUE).value


def test_photo_without_a_box_is_named(entry, course, shoot, tmp_path):
    folder = shoot("a.png", *MARKS.items())
    cv2.imwrite(str(folder / "blurred.jpg"), np.full((900, 1200, 3), 200, np.uint8))
    assert any("blurred.jpg" in n for n in run(entry, course, folder, tmp_path)[1])


def test_box_of_another_course_file_is_refused(files, entry, course, shoot, tmp_path):
    folder = shoot("a.png", *MARKS.items())
    files.edit_course("max = 20", "max = 15")
    files.edit_course("max = 20", "max = 25")
    with pytest.raises(InputError, match="printed"):
        run(entry, load_course(files.course), folder, tmp_path)


def test_unknown_assessment(entry, course, tmp_path):
    with pytest.raises(InputError, match="mid, final"):
        photos.write_boxes(tmp_path / "b.docx", entry, course, "midterm")


def test_never_overwrites(entry, course, shoot, tmp_path):
    folder = shoot("a.png", *MARKS.items())
    before = entry.read_bytes()
    with pytest.raises(FileExistsError):
        photos.read_photos(entry, course, "mid", folder, Reader(), "arabic", entry)
    assert entry.read_bytes() == before


def test_second_assessment_adds_to_the_same_file(entry, course, shoot, tmp_path):
    first, _ = run(entry, course, shoot("a.png", *MARKS.items()), tmp_path)
    confirm(first)
    again, _ = run(first, course, shoot("a.png", *MARKS.items()), tmp_path, "again.xlsx")
    ws = load_workbook(again)["Photos"]
    assert ws.max_row == 7 and [ws.cell(r, photos.CHECKED).value for r in (2, 5)] == ["yes", None]
    assert len(ws._images) == 6


def test_choose_the_best_allowed_mark():
    scores = np.full((4, 22), -20.0)
    scores[0, 14] = scores[1, 20] = scores[2, 15] = scores[3, 21] = 5  # Western 4 . 5 end
    assert photos.choose(scores, "western", Fraction(5)) == Fraction(9, 2)
    assert photos.choose(scores, "western", Fraction(4)) is None  # above the maximum
    blank = np.full((4, 22), -20.0)
    blank[:, 21] = 5
    assert photos.choose(blank, "arabic", Fraction(5)) is None


def test_reader_file_that_is_not_one(tmp_path):
    (tmp_path / "bad.onnx").write_bytes(b"not a model")
    for name in ("bad.onnx", "absent.onnx"):
        with pytest.raises(InputError, match=name):
            photos.Reader(tmp_path / name)


def test_printed_pages_are_read(entry, course, tmp_path):
    """The picture that goes to the printer, edge included, is found again."""
    photos.write_boxes(tmp_path / "b.docx", entry, course, "mid")
    parts = Document(tmp_path / "b.docx").part.package.iter_parts()
    pictures = [cv2.imdecode(np.frombuffer(p.blob, np.uint8), 1) for p in parts if p.content_type == "image/png"]
    found = photos.find_boxes(page(pictures), course, "mid")[0]
    assert sorted(k for k, _ in found) == [k for k, _ in PEOPLE]


def test_files_that_are_not_read_are_named(entry, course, shoot, tmp_path):
    """An iPhone saves HEIC unless told otherwise. Leaving those out in silence would lose papers."""
    folder = shoot("a.png", *MARKS.items())
    (folder / "IMG_1.HEIC").write_bytes(b"x")
    (folder / ".DS_Store").write_bytes(b"x")
    text = " ".join(run(entry, course, folder, tmp_path)[1])
    assert "IMG_1.HEIC" in text and "JPG" in text and "DS_Store" not in text


def test_folder_of_heic_only_says_what_to_do(entry, course, tmp_path):
    folder = tmp_path / "heic"
    folder.mkdir()
    (folder / "IMG_1.HEIC").write_bytes(b"x")
    with pytest.raises(InputError, match="HEIC"):
        run(entry, course, folder, tmp_path)


def test_another_kind_of_model_is_refused(tmp_path):
    """A valid ONNX file that does not read marks: one Relu, so the answer has the wrong shape."""

    def field(n, value):
        if isinstance(value, int):
            return bytes([n << 3, value])
        value = value.encode() if isinstance(value, str) else value
        return bytes([n << 3 | 2, len(value)]) + value

    def tensor(name):
        shape = b"".join(field(1, field(1, d)) for d in (1, 1, 64, 100))
        return field(1, name) + field(2, field(1, field(1, 1) + field(2, shape)))

    node = field(1, "x") + field(2, "y") + field(3, "r") + field(4, "Relu")
    graph = field(1, node) + field(2, "g") + field(11, tensor("x")) + field(12, tensor("y"))
    (tmp_path / "other.onnx").write_bytes(field(1, 8) + field(7, graph) + field(8, field(1, "") + field(2, 13)))
    with pytest.raises(InputError, match="other.onnx.*does not read marks"):
        photos.Reader(tmp_path / "other.onnx")


def test_paper_read_twice_counts_once(entry, course, shoot, tmp_path):
    first, _ = run(entry, course, shoot("a.png", *MARKS.items()), tmp_path)
    again, _ = run(first, course, shoot("a.png", *MARKS.items()), tmp_path, "again.xlsx")
    assert photo_papers(again) == [{"assessment": "Midterm exam", "reader": "reader.onnx", "papers": 3}]


def test_small_code_of_a_long_exam_is_read():
    """Fifteen questions leave little room for the code when the box is printed on A4."""
    from types import SimpleNamespace as N

    items = [N(id=f"q{i}", assessment="a", max=Fraction(2)) for i in range(15)]
    long = N(assessments=[N(id="a", name="A")], items=items)
    keys = [f"K{i:04}" for i in range(12)]
    small = [cv2.resize(photos.draw_box(long, "a", k), (1500, 81), interpolation=cv2.INTER_AREA) for k in keys]
    sheet = page(small, tilt=1.5)
    found = photos.find_boxes(cv2.GaussianBlur(sheet, (0, 0), 0.8), long, "a")[0]
    assert len(found) >= 11
