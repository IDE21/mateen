"""Command line: mateen template, mateen draft (optional), then mateen build."""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from .assessment import Results, evaluate
from .audit import write_audit
from .drafts import fingerprint, places, read_drafts, suggest, write_drafts
from .engine import EngineError, LocalModel
from .inputs import load_course, load_grades
from .matrix import write_matrix
from .model import Course, InputError, Student
from .report import report_filename, write_report
from .roster import load_roster
from .template import write_template


def _load(course_path: Path, grades_path: Path) -> tuple[Course, list[Student], Results]:
    course = load_course(course_path)
    students, warnings = load_grades(grades_path, course)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return course, students, evaluate(course, students)


def build(course_path: Path, grades_path: Path, out: Path, drafts_path: Path | None) -> list[Path]:
    course, students, results = _load(course_path, grades_path)
    drafts = read_drafts(drafts_path, course, results) if drafts_path else None

    out.mkdir(parents=True, exist_ok=True)
    # Finish all three files before replacing anything from an earlier run.
    with tempfile.TemporaryDirectory(dir=out, prefix=".mateen-") as tmp:
        work = Path(tmp)
        # By code, so the matrix does not follow the order of the class list.
        by_code = sorted(students, key=lambda s: s.key)
        write_matrix(work / "matrix.xlsx", course, by_code, results)
        write_report(work / report_filename(course), course, results, drafts.rows if drafts else ())
        write_audit(
            work / "audit.json", course, results, [course_path, grades_path], students,
            (drafts_path, drafts) if drafts else None,
        )  # fmt: skip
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


def _draft(args) -> None:
    course, _, results = _load(args.course, args.grades)
    if args.out.exists():
        raise FileExistsError  # before the slow part
    print("Writing suggestions on this computer. This can take a few minutes.", file=sys.stderr)
    with LocalModel(args.model, args.engine) as local:
        rows, dropped = suggest(places(course, results), local.ask)
    write_drafts(args.out, rows, fingerprint(course, results), args.model.name)
    if dropped:
        print(f"note: no usable suggestion for: {', '.join(dropped)}", file=sys.stderr)


def _template(args) -> None:
    course = load_course(args.course)
    if args.out.exists():
        raise FileExistsError
    students, notes = load_roster(args.students, course) if args.students else ([], [])
    write_template(args.out, course, students)
    for note in notes:
        print(f"note: {note}", file=sys.stderr)


def _new_workbook(args) -> int:
    """template and draft: each creates one workbook and never replaces a file."""
    out = args.out
    try:
        if out.suffix.lower() != ".xlsx":
            raise InputError([f"{out.name}: the file name must end in .xlsx."])
        if args.command == "draft":
            _draft(args)
        else:
            _template(args)
    except InputError as e:
        return _report_problems(e)
    except FileExistsError:
        print(f"{out} already exists and was not changed. Choose another name.", file=sys.stderr)
        return 1
    except EngineError as e:
        print(e, file=sys.stderr)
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
    cmd.add_argument("--drafts", type=Path, help="reviewed drafts.xlsx; only accepted rows are used")
    cmd = commands.add_parser("template", help="write an empty grades.xlsx for a course file")
    cmd.add_argument("course", type=Path, help="course.toml")
    cmd.add_argument("--students", type=Path, help="your own student list (.xlsx), to fill in the rows")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to create")
    cmd = commands.add_parser("draft", help="suggest report wording with a model on this computer")
    cmd.add_argument("course", type=Path, help="course.toml")
    cmd.add_argument("grades", type=Path, help='grades.xlsx with a "Grades" sheet')
    cmd.add_argument("--model", type=Path, required=True, help="model file (.gguf)")
    cmd.add_argument("--engine", default="llama-server", help="path of llama-server, if not on PATH")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to review")
    args = parser.parse_args(argv)
    if args.command != "build":
        return _new_workbook(args)
    try:
        written = build(args.course, args.grades, args.out, args.drafts)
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
