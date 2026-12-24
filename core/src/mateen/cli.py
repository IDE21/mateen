"""Command line: mateen build COURSE GRADES --out DIR."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

from .assessment import evaluate
from .audit import write_audit
from .inputs import load_course, load_grades
from .matrix import write_matrix
from .model import InputError
from .report import report_filename, write_report


def build(course_path: Path, grades_path: Path, out: Path) -> list[Path]:
    course = load_course(course_path)
    students, warnings = load_grades(grades_path, course)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    results = evaluate(course, students)

    out.mkdir(parents=True, exist_ok=True)
    # Finish all three files before replacing anything from an earlier run.
    with tempfile.TemporaryDirectory(dir=out, prefix=".mateen-") as tmp:
        work = Path(tmp)
        write_matrix(work / "matrix.xlsx", course, students, results)
        write_report(work / report_filename(course), course, results)
        write_audit(work / "audit.json", course, results, [course_path, grades_path], students)
        written = []
        for name in ("matrix.xlsx", report_filename(course), "audit.json"):
            os.replace(work / name, out / name)
            written.append(out / name)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mateen", description="Local course-quality assistant.")
    commands = parser.add_subparsers(dest="command", required=True)
    cmd = commands.add_parser("build", help="build the CLO matrix, draft report and audit file")
    cmd.add_argument("course", type=Path, help="course.toml")
    cmd.add_argument("grades", type=Path, help='grades.xlsx with a "Grades" sheet')
    cmd.add_argument("--out", type=Path, required=True, help="output folder")
    args = parser.parse_args(argv)
    try:
        written = build(args.course, args.grades, args.out)
    except InputError as e:
        print("Nothing was written. Fix these problems and run again:", file=sys.stderr)
        for problem in e.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"Could not write the output: {e}", file=sys.stderr)
        return 1
    for path in written:
        print(path)
    return 0
