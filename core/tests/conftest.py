import shutil
import subprocess
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

GOLDEN_TOML = """
[course]
code = "DS2221"
title = "Data Structures"
program = "Data Science"
department = "Information Science"
college = "Computing"
institution = "Example University"
academic_year = "2026-2027"
semester = "First"
instructor = "Example Instructor"
coordinator = "Example Coordinator"
section = "01"

[policy]
mastery_threshold = 0.80
source = "Test policy"

[[assessments]]
id = "mid"
name = "Midterm exam"
weight = 40

[[assessments]]
id = "final"
name = "Final exam"
weight = 60

[[clos]]
code = "1.1"
domain = "knowledge"
text = "Explain core structures"
plo = "K3"
target = 0.75

[[clos]]
code = "2.1"
domain = "skills"
text = "Choose a structure"
plo = "S4"
target = 0.75

[[items]]
id = "m1"
assessment = "mid"
max = 20
clo = "1.1"

[[items]]
id = "m2"
assessment = "mid"
max = 20
clo = "2.1"

[[items]]
id = "f1"
assessment = "final"
max = 30
clo = "1.1"

[[items]]
id = "f2"
assessment = "final"
max = 30
clo = "2.1"
"""

HEADER = ["student_key", "status", "m1", "m2", "f1", "f2"]
GOLDEN_ROWS = [
    ["S1", None, 20, 20, 30, 30],
    ["S2", None, 16, 10, 24, 15],
    ["S3", None, 15, 20, 24, 30],
    ["S4", None, "absent", 20, 30, 30],
    ["S5", "active", "excused", 20, 24, 30],
    ["S6", "withdrawn", None, None, None, None],
]


class Files:
    """Writes a course file and a grade file, golden by default."""

    def __init__(self, root: Path):
        self.course = root / "course.toml"
        self.grades = root / "grades.xlsx"
        self.write_course(GOLDEN_TOML)
        self.write_grades(GOLDEN_ROWS)

    def write_course(self, text: str) -> None:
        self.course.write_text(text, encoding="utf-8")

    def edit_course(self, old: str, new: str) -> None:
        text = self.course.read_text(encoding="utf-8")
        assert old in text
        self.write_course(text.replace(old, new, 1))

    def write_grades(self, rows, header=HEADER, sheet="Grades") -> None:
        wb = Workbook()
        ws = wb.active
        ws.title = sheet
        ws.append(header)
        for row in rows:
            ws.append(row)
        wb.save(self.grades)


@pytest.fixture
def files(tmp_path):
    return Files(tmp_path)


@pytest.fixture
def recalc(tmp_path):
    """Open a workbook in LibreOffice so formulas get real values."""

    def _recalc(path: Path):
        soffice = shutil.which("soffice")
        assert soffice, "LibreOffice (soffice) is required to test the workbook formulas"
        out = tmp_path / "recalculated"
        subprocess.run(
            [soffice, f"-env:UserInstallation={(tmp_path / 'lo').as_uri()}", "--headless",
             "--convert-to", "xlsx", "--outdir", str(out), str(path)],
            check=True, capture_output=True, timeout=120,
        )  # fmt: skip
        return load_workbook(out / path.name, data_only=True)

    return _recalc
