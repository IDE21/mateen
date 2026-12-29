import json
import os
import shutil
import stat
import subprocess
import sys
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
    if os.name == "nt":
        pytest.skip("LibreOffice is not on the Windows test computer")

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


FAKE = """import json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
args = dict(zip(sys.argv[1:], sys.argv[2:]))
open({log!r}, "w").write(json.dumps([os.getpid(), sys.argv[1:], os.environ.get("LLAMA_API_KEY")]))
if {mode!r} == "crash":
    print("error: bad model file", file=sys.stderr); sys.exit(1)
class H(BaseHTTPRequestHandler):
    def reply(self, code, data):
        self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(data).encode())
    def do_GET(self):
        self.reply(200, {{"status": "ok"}})
    def do_POST(self):
        if self.headers["Authorization"] != "Bearer " + os.environ["LLAMA_API_KEY"]:
            return self.reply(401, {{}})
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if {mode!r} == "hang":
            open({log!r} + ".asked", "w").close(); time.sleep(60)
        text = "not json" if {mode!r} == "garbage" else json.dumps({{"next_step": str(body.get("seed"))}})
        self.reply(200, {{"choices": [{{"message": {{"content": text}}}}]}})
    def log_message(self, *a): pass
HTTPServer((args["--host"], int(args["--port"])), H).serve_forever()
"""


@pytest.fixture
def fake(tmp_path):
    if os.name == "nt":
        pytest.skip("the stand-in is a shell script; Windows uses the real engine in the self-test")

    def _fake(mode="ok"):
        log, exe, model = tmp_path / "log.json", tmp_path / "llama-server", tmp_path / "m.gguf"
        script = tmp_path / "fake.py"
        script.write_text(FAKE.format(log=str(log), mode=mode))
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        model.write_bytes(b"GGUF")
        return exe, model, lambda: json.loads(log.read_text())

    return _fake


def gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False
