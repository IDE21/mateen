"""Tests 9, 12 and 14: damaged and hostile files, nothing about a student leaves, and killed at a bad moment."""

import os
import random
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from base import GOLDEN_ROWS, HEADER, Files
from docx import Document
from openpyxl import Workbook, load_workbook
from test_errors import course

from mateen.cli import build, main
from mateen.inputs import load_course, load_grades
from mateen.intake import read_questions, read_specification
from mateen.model import InputError
from mateen.review import confirm, view
from mateen.roster import load_roster

SECONDS = 30


def rewrite(path: Path, part: str, change) -> None:
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts[part] = change(parts[part])
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)


def paper(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("Question 1 (10 marks): Define a router and a switch.")
    doc.save(path)
    return path


ENTITY = b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]>'
LAUGHS = b"<!DOCTYPE x [<!ENTITY a0 'ha'>" + b"".join(b"<!ENTITY a%d '%s'>" % (n, b"&a%d;" % (n - 1) * 10) for n in range(1, 10)) + b"]>"


def declare(entity: bytes, use: bytes):
    def change(data: bytes) -> bytes:
        body = data.split(b"?>", 1)[-1]
        return b"<?xml version=\"1.0\" encoding=\"UTF-8\"?>" + entity + body.replace(b"Define", use, 1).replace(b"student_key", use, 1)

    return change


BROKEN = {
    "empty": lambda p: p.write_bytes(b""),
    "noise": lambda p: p.write_bytes(random.Random(1).randbytes(50_000)),
    "cut in half": lambda p: p.write_bytes(p.read_bytes()[: p.stat().st_size // 2]),
    "locked with a password": lambda p: p.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 5000),
    "a page saved as Office": lambda p: p.write_text("<html><table><tr><td>Q1</td></tr></table></html>", encoding="utf-8"),
    "a zip of something else": lambda p: zipfile.ZipFile(p, "w").writestr("a.txt", "hello"),
    "a file inside is damaged": lambda p: rewrite(p, "word/document.xml" if p.suffix == ".docx" else "xl/worksheets/sheet1.xml", lambda d: d[: len(d) // 2]),
}  # fmt: skip


@pytest.mark.parametrize("name", BROKEN)
def test_a_damaged_file_gets_a_clear_message(files, tmp_path, name):
    known = load_course(files.course)
    word, sheet = paper(tmp_path / "p.docx"), files.grades
    BROKEN[name](word)
    BROKEN[name](sheet)
    for read in (lambda: read_specification(word), lambda: read_questions(word, [], []), lambda: load_grades(sheet, known), lambda: load_roster(sheet, known)):
        began = time.monotonic()
        with pytest.raises(InputError) as e:
            read()
        assert time.monotonic() - began < SECONDS and all(p.startswith(("p.docx", "grades.xlsx")) for p in e.value.problems), e.value.problems


@pytest.mark.parametrize("entity,use", [(ENTITY, b"&a;"), (LAUGHS, b"&a9;")])
def test_a_hostile_file_reads_nothing_and_fills_nothing(files, tmp_path, entity, use):
    """A file that points at another file on the computer, and one that unfolds without end."""
    known = load_course(files.course)
    word, sheet = paper(tmp_path / "p.docx"), files.grades
    rewrite(word, "word/document.xml", declare(entity, use))
    rewrite(sheet, "xl/worksheets/sheet1.xml", declare(entity, use))
    began = time.monotonic()
    for read in (lambda: read_questions(word, [], []), lambda: load_grades(sheet, known)):
        try:
            assert "root:" not in repr(found := read()) and len(repr(found)) < 100_000
        except InputError as e:
            assert "root:" not in repr(e.problems) and len(repr(e.problems)) < 5000
    assert time.monotonic() - began < SECONDS


def test_a_sheet_with_a_million_empty_rows(files):
    wb = load_workbook(files.grades)
    wb["Grades"].cell(1_048_576, 1).number_format = "0.00"  # one click on a column letter in Excel can do this
    wb.save(files.grades)
    began = time.monotonic()
    students, _ = load_grades(files.grades, load_course(files.course))
    assert len(students) == len(GOLDEN_ROWS) and time.monotonic() - began < SECONDS


def test_a_hidden_student_is_not_left_out_in_silence(files):
    wb = load_workbook(files.grades)
    wb["Grades"].row_dimensions[3].hidden = True
    wb.save(files.grades)
    students, notes = load_grades(files.grades, load_course(files.course))
    assert len(students) == len(GOLDEN_ROWS) and any("hidden" in n for n in notes)


def test_a_long_paper(tmp_path):
    doc = Document()
    for n in range(1, 61):
        doc.add_paragraph(f"Question {n} ({n % 9 + 1} marks): Explain topic number {n} of this course.")
        for _ in range(60):
            doc.add_paragraph("A line of the text that belongs to the question above, as long as in a real case study.")
    doc.save(tmp_path / "p.docx")
    began = time.monotonic()
    found = read_questions(tmp_path / "p.docx", [], [])
    assert [q.marks for q in found] == [n % 9 + 1 for n in range(1, 61)] and time.monotonic() - began < 10


# --- 12. No student leaves

MAY_HOLD_NAMES = {"list.xlsx", "entry.xlsx", "grades.xlsx"}  # written before the test: the instructor's own list and the entry files
NAMES = ("Zaynab Testperson", "زينب المثال", "443812345", "٤٤٣٨١٢٣٤٦")


def words_in(path: Path) -> str:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return "\n".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist()) + "\n".join(z.namelist())
    return path.read_bytes().decode("utf-8", "ignore")


def test_no_student_is_found_outside_the_entry_files(tmp_path, monkeypatch, capfd):
    work, temp = tmp_path / "work", tmp_path / "temp"
    work.mkdir()
    temp.mkdir()
    monkeypatch.setenv("TMPDIR", str(temp))
    monkeypatch.setattr("tempfile.tempdir", str(temp))
    files = Files(work)
    wb = Workbook()
    for row in (["Student ID", "Name", "Midterm exam"], [443812345, NAMES[0], 40], ["٤٤٣٨١٢٣٤٦", NAMES[1], 26]):
        wb.active.append(row)
    wb.save(work / "list.xlsx")
    assert main(["template", str(files.course), "--students", str(work / "list.xlsx"), "--out", str(work / "entry.xlsx")]) == 0
    rows = [list(r) for r in GOLDEN_ROWS]
    rows[1][0], rows[2][0] = NAMES[2], NAMES[3]  # typed by hand where a code belongs
    rows[5][3] = NAMES[0]  # a remark beside a student who withdrew
    files.write_grades(rows, HEADER)
    assert main(["build", str(files.course), str(files.grades), "--out", str(work / "out")]) == 0
    files.write_grades([*rows[:2], [NAMES[1], None, "x", 99, 1, 1]], HEADER)  # and when Mateen refuses the file
    assert main(["build", str(files.course), str(files.grades), "--out", str(work / "out2")]) == 2
    said = capfd.readouterr()
    found = {str(p.relative_to(tmp_path)): [n for n in NAMES if n in words_in(p)] for p in tmp_path.rglob("*") if p.is_file()}
    assert found["work/list.xlsx"], "the search itself does not work"
    leaks = {p: n for p, n in found.items() if n and Path(p).name not in MAY_HOLD_NAMES}
    assert not leaks and not [n for n in NAMES if n in said.out + said.err], (leaks, said)


# --- 14. Killed at a bad moment


@pytest.mark.skipif(os.name == "nt", reason="ends the program the way a Mac or Linux does")
def test_killed_while_saving(tmp_path):
    """Each confirmation that Mateen reported is in the file, and the file opens, wherever the end fell."""
    book = course(tmp_path)
    rows = [q["row"] for q in view(book)["questions"]]
    code = ("import sys\nfrom pathlib import Path\nfrom mateen.review import change\n"
            "n = 0\nwhile True:\n    n += 1\n    change(Path(sys.argv[1]), 'questions', int(sys.argv[2]), 'marks', str(n))\n    print(n, flush=True)\n")  # fmt: skip
    rng = random.Random(4)
    for _ in range(int(os.environ.get("MATEEN_COURSES", "8"))):
        p = subprocess.Popen([sys.executable, "-c", code, str(book), str(rows[0])], stdout=subprocess.PIPE, text=True)
        p.stdout.readline()
        time.sleep(rng.uniform(0, 0.15))
        p.send_signal(signal.SIGKILL)
        told = [int(x) for x in p.stdout.read().split()] or [1]
        p.wait()
        assert float(view(book)["questions"][0]["marks"]) >= told[-1]
    for p in tmp_path.glob(".mateen-*"):
        os.utime(p, (0, 0))  # as if a minute had passed
    confirm(book, rows)
    build_left = [p.name for p in tmp_path.iterdir() if p.name.startswith(".mateen-")]
    assert not build_left, build_left


def test_killed_while_the_report_is_written(files, tmp_path, monkeypatch):
    """The three files of a report are changed together or not at all."""
    out = tmp_path / "out"
    build(files.course, files.grades, out, None, lambda n: None)
    first = {p.name: p.read_bytes() for p in out.iterdir()}
    monkeypatch.setattr("mateen.cli.write_audit", lambda *a: (_ for _ in ()).throw(OSError("the disk is full")))
    with pytest.raises(OSError):
        build(files.course, files.grades, out, None, lambda n: None)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == first
