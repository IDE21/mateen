"""Command line: mateen template COURSE --out FILE, then mateen build COURSE GRADES --out DIR."""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from .assessment import evaluate
from .audit import write_audit
from .inputs import load_course, load_grades
from .matrix import write_matrix
from .model import InputError
from .report import report_filename, write_report
from .template import write_template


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
        return _install(work, out, ["matrix.xlsx", report_filename(course), "audit.json"])


def _install(work: Path, out: Path, names: list[str]) -> list[Path]:
    """Move the new files into place, or put every earlier file back if one is locked."""
    backup = work / "earlier"
    backup.mkdir()
    for name in names:
        if (out / name).exists():
            shutil.copy2(out / name, backup / name)
    moved = []
    try:
        for name in names:
            os.replace(work / name, out / name)
            moved.append(name)
    except OSError:
        for name in moved:
            if (backup / name).exists():
                os.replace(backup / name, out / name)
            else:
                (out / name).unlink()
        raise
    return [out / name for name in names]


def _report_problems(error: InputError) -> int:
    print("Nothing was written. Fix these problems and run again:", file=sys.stderr)
    for problem in error.problems:
        print(f"  - {problem}", file=sys.stderr)
    return 2


def _template(course_path: Path, out: Path) -> int:
    try:
        if out.suffix.lower() != ".xlsx":
            raise InputError([f"{out.name}: the file name must end in .xlsx."])
        write_template(out, load_course(course_path))
    except InputError as e:
        return _report_problems(e)
    except FileExistsError:
        print(f"{out} already exists and was not changed. Choose another name.", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Could not write the file: {e}", file=sys.stderr)
        return 1
    print(out)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mateen", description="Local course-quality assistant.")
    commands = parser.add_subparsers(dest="command", required=True)
    cmd = commands.add_parser("build", help="build the CLO matrix, draft report and audit file")
    cmd.add_argument("course", type=Path, help="course.toml")
    cmd.add_argument("grades", type=Path, help='grades.xlsx with a "Grades" sheet')
    cmd.add_argument("--out", type=Path, required=True, help="output folder")
    cmd = commands.add_parser("template", help="write an empty grades.xlsx for a course file")
    cmd.add_argument("course", type=Path, help="course.toml")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to create")
    args = parser.parse_args(argv)
    if args.command == "template":
        return _template(args.course, args.out)
    try:
        written = build(args.course, args.grades, args.out)
    except InputError as e:
        return _report_problems(e)
    except OSError as e:
        print(
            f"Could not write the output: {e}\n"
            "Close any output file that is open, then run again. Earlier files were kept.",
            file=sys.stderr,
        )
        return 1
    for path in written:
        print(path)
    others = sorted(
        p.name for p in args.out.glob("*.docx") if p not in written and not p.name.startswith("~$")
    )
    if others:
        print(f"note: not updated by this run: {', '.join(others)}", file=sys.stderr)
    return 0
