import hashlib
import json
import os
import socket
from pathlib import Path

import pytest
from conftest import GOLDEN_ROWS, HEADER

from mateen.assessment import evaluate
from mateen.cli import main
from mateen.inputs import load_course, load_grades

EXAMPLE = Path(__file__).parents[2] / "examples" / "data-structures"
OUTPUTS = {"matrix.xlsx", "DataStructures-2221-01.docx", "audit.json"}


def build(files, out):
    return main(["build", str(files.course), str(files.grades), "--out", str(out)])


def names(folder):
    return {p.name for p in folder.iterdir()} if folder.exists() else set()


def test_build_golden(files, tmp_path):
    out = tmp_path / "out" / "nested"
    assert build(files, out) == 0
    assert names(out) == OUTPUTS
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    clo = audit["clos"][0]
    assert (clo["code"], clo["achieved"], clo["counted"], clo["actual"], clo["target"]) == (
        "1.1", 3, 5, 0.6, 0.75,
    )  # fmt: skip
    assert clo["items"] == ["m1", "f1"]
    assert clo["source_ranges"] == ["Grades!C2:C7", "Grades!E2:E7"]
    assert audit["policy"] == {"mastery_threshold": 0.8, "source": "Test policy"}
    assert audit["mateen_version"]
    assert audit["inputs"][1] == {
        "name": "grades.xlsx",
        "sha256": hashlib.sha256(files.grades.read_bytes()).hexdigest(),
    }


def test_audit_follows_column_order_in_the_file(files, tmp_path):
    order = [0, 1, 4, 5, 2, 3]
    files.write_grades([[r[i] for i in order] for r in GOLDEN_ROWS], [HEADER[i] for i in order])
    assert build(files, tmp_path / "out") == 0
    audit = json.loads((tmp_path / "out" / "audit.json").read_text(encoding="utf-8"))
    assert audit["clos"][0]["actual"] == 0.6
    assert audit["clos"][0]["source_ranges"] == ["Grades!E2:E7", "Grades!C2:C7"]


def test_bad_input(files, tmp_path, capsys):
    files.write_grades([["S1", None, None, 20, 30, 30]])
    assert build(files, tmp_path / "out") == 2
    assert "C2" in capsys.readouterr().err
    assert names(tmp_path / "out") == set()


def test_failed_run_keeps_previous_output(files, tmp_path, monkeypatch):
    out = tmp_path / "out"
    build(files, out)
    before = {p.name: p.read_bytes() for p in out.iterdir()}

    def broken(*args):
        raise OSError("disk full")

    monkeypatch.setattr("mateen.cli.write_audit", broken)
    files.edit_course('title = "Data Structures"', 'title = "Changed"')
    assert build(files, out) == 1
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_out_is_a_file(files, tmp_path, capsys):
    (tmp_path / "out").write_text("x")
    assert build(files, tmp_path / "out") == 1
    assert "out" in capsys.readouterr().err


def test_warning_goes_to_stderr(files, tmp_path, capsys):
    files.write_grades([["443001234", None, 20, 20, 30, 30]])
    assert build(files, tmp_path / "out") == 0
    captured = capsys.readouterr()
    assert "A2" in captured.err and "443001234" not in captured.err + captured.out


@pytest.mark.parametrize("bad", [False, True])
def test_no_student_keys_leak(files, tmp_path, capsys, bad):
    rows = [["KEY-ALPHA", None, 99 if bad else 20, 20, 30, 30], ["KEY-BETA", "withdrawn"]]
    files.write_grades(rows)
    assert build(files, tmp_path / "out") == (2 if bad else 0)
    captured = capsys.readouterr()
    text = captured.out + captured.err
    if not bad:
        text += (tmp_path / "out" / "audit.json").read_text(encoding="utf-8")
    assert "KEY-" not in text


def test_no_network(files, tmp_path, monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", blocked)
    assert build(files, tmp_path / "out") == 0


def test_example_builds(tmp_path):
    course = load_course(EXAMPLE / "course.toml")
    students, warnings = load_grades(EXAMPLE / "grades.xlsx", course)
    results = evaluate(course, students)
    assert len(students) == 30 and warnings == []
    assert [a.weight for a in course.assessments] == [30, 15, 15, 40]
    assert [(r.clo.code, r.weight) for r in results.clos] == [
        ("1.1", 20), ("1.2", 20), ("2.1", 25), ("2.2", 25), ("3.1", 5), ("3.2", 5),
    ]  # fmt: skip
    words = {v for s in students for v in s.scores.values() if isinstance(v, str)}
    assert words == {"absent", "excused"} and any(s.status == "withdrawn" for s in students)
    args = [str(EXAMPLE / "course.toml"), str(EXAMPLE / "grades.xlsx")]
    assert main(["build", *args, "--out", str(tmp_path / "out")]) == 0


def test_locked_file_keeps_the_previous_set(files, tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    build(files, out)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    replace = os.replace

    def locked(src, dst):
        if Path(dst) == out / "DataStructures-2221-01.docx":
            raise PermissionError("file is open")
        replace(src, dst)

    monkeypatch.setattr(os, "replace", locked)
    files.edit_course("target = 0.75", "target = 0.5")
    assert build(files, out) == 1
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
    assert "Close" in capsys.readouterr().err


def test_other_reports_in_the_folder_are_mentioned(files, tmp_path, capsys):
    out = tmp_path / "out"
    build(files, out)
    assert "note" not in capsys.readouterr().err
    files.edit_course('section = "01"', 'section = "02"')
    assert build(files, out) == 0
    assert "DataStructures-2221-01.docx" in capsys.readouterr().err
    assert (out / "DataStructures-2221-01.docx").exists()
