"""Files that must not hurt the computer, and writes that must not lose anything."""

import os
import signal
import subprocess
import sys
import time
import zipfile

import pytest
from conftest import gone
from docx import Document
from openpyxl import Workbook, load_workbook

from mateen.check import open_check
from mateen.files import save_new, save_over
from mateen.intake import read_specification
from mateen.inputs import load_course, load_grades
from mateen.model import InputError
from mateen.roster import load_roster


def bomb(path, part):
    """A real file with one part that unpacks to 60 MB from a few kilobytes."""
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts[part] = parts[part] + b" " * 60_000_000
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)
    assert path.stat().st_size < 200_000


def test_a_workbook_that_unpacks_to_a_giant_is_refused(files, tmp_path):
    course = load_course(files.course)
    bomb(files.grades, "xl/worksheets/sheet1.xml")
    for read in (lambda: load_grades(files.grades, course), lambda: load_roster(files.grades, course), lambda: open_check(files.grades)):
        with pytest.raises(InputError, match="too large"):
            read()


def test_a_word_file_that_unpacks_to_a_giant_is_refused(tmp_path):
    path = tmp_path / "s.docx"
    Document().save(path)
    bomb(path, "word/document.xml")
    with pytest.raises(InputError, match="too large"):
        read_specification(path)


def test_a_new_file_appears_whole_or_not_at_all(tmp_path):
    path = tmp_path / "course.xlsx"

    def half(made):
        made.write_bytes(b"half")
        assert not path.exists()
        raise OSError("the disk is full")

    with pytest.raises(OSError, match="full"):
        save_new(path, half)
    assert list(tmp_path.iterdir()) == []
    save_new(path, lambda made: made.write_bytes(b"whole"))
    with pytest.raises(FileExistsError):
        save_new(path, lambda made: made.write_bytes(b"other"))
    assert path.read_bytes() == b"whole" and list(tmp_path.iterdir()) == [path]


def test_an_old_file_stays_when_the_new_one_fails(tmp_path):
    path = tmp_path / "course.xlsx"
    Workbook().save(path)
    path.chmod(0o640)

    def fail(made):
        raise OSError("the disk is full")

    with pytest.raises(OSError, match="full"):
        save_over(path, fail)
    assert load_workbook(path) and list(tmp_path.iterdir()) == [path]
    save_over(path, lambda made: made.write_bytes(b"new"))
    assert path.read_bytes() == b"new" and (os.name == "nt" or path.stat().st_mode & 0o777 == 0o640)


@pytest.mark.skipif(os.name == "nt", reason="Windows ends the engine with a job, tested in windows-test.ps1")
def test_the_engine_ends_when_mateen_is_killed(fake):
    exe, model, log = fake()
    code = (
        "import sys, time\nfrom pathlib import Path\nfrom mateen.engine import LocalModel\n"
        f"with LocalModel(Path({str(model)!r}), {str(exe)!r}):\n    print('ready', flush=True)\n    time.sleep(60)\n"
    )
    mateen = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    assert mateen.stdout.readline() == "ready\n"
    pid = log()[0]
    assert not gone(pid)
    mateen.send_signal(signal.SIGKILL)
    mateen.wait()
    end = time.monotonic() + 10
    while not gone(pid):
        assert time.monotonic() < end
        time.sleep(0.05)
