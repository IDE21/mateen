"""Command line: mateen read (or a course.toml of your own), template, boxes and photos (optional), draft (optional), then build."""

import argparse
import os
import shutil
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from .assessment import Results, close_calls, evaluate
from .audit import write_audit
from .check import write_check
from .drafts import fingerprint, places, read_drafts, suggest, write_drafts
from .engine import EngineError, LocalModel
from .inputs import load_course, personal
from .form import check_form, fill_form
from .intake import Question, Specification, read_questions, read_specification, repeated
from .matrix import write_matrix
from .model import Course, InputError, Student
from .names import output_names, plain_names
from .propose import Interrupted, propose
from .report import write_report
from .roster import load_roster
from .sections import Section, combine
from .template import write_template

FEW = 5  # students: below it a share says something about each of them


def _warn(text: str) -> None:
    print(f"warning: {text}", file=sys.stderr)


def load(course_path: Path, grades_path: Path, warn=_warn, more: Sequence[Section] = ()) -> tuple[Course, list[Student], Results]:
    """more: the other sections of the course, to stand in the same report."""
    course, students, warnings = combine(load_course(course_path), grades_path, more)
    for warning in warnings:
        warn(warning)
    results = evaluate(course, students)
    if 0 < results.completed < FEW:
        warn(f"Only {results.completed} students completed the course, so a share can show how one of them did.")
    return course, students, results


def build(
    course_path: Path, grades_path: Path, out: Path, drafts_path: Path | None, warn=_warn, form: Path | None = None, left: list[str] | None = None,
    more: Sequence[Section] = (), clear: bool = False,
) -> list[Path]:
    """The files, the main one first. clear: names that say what each file is, for people. form: an empty copy of the official form, to fill in as well. left: gets the places in it that stay with the instructor."""
    course, students, results = load(course_path, grades_path, warn, more)
    drafts = read_drafts(drafts_path, course, results) if drafts_path else None
    if form:
        check_form(form)  # before the folder is made

    out.mkdir(parents=True, exist_ok=True)
    # Finish all the files before replacing anything from an earlier run.
    with tempfile.TemporaryDirectory(dir=out, prefix=".mateen-") as tmp:
        work = Path(tmp)
        # By code, so the matrix does not follow the order of the class list.
        shown = [replace(s, key=f"row {s.row}") if personal(s.key) else s for s in students]
        order = list(dict.fromkeys(s.section for s in students))
        by_code = sorted(shown, key=lambda s: (order.index(s.section), s.key))
        if more:  # two sections may use the same code
            by_code = [replace(s, key=f"{s.section} / {s.key}") for s in by_code]
        names, filled = (output_names if clear else plain_names)(course, bool(form)), None
        write_matrix(work / names["matrix"], course, by_code, results)
        write_report(work / names["report"], course, results, drafts.rows if drafts else ())
        if form:
            filled = form, fill_form(form, work / names["form"], course, results, drafts.rows if drafts else ())
            if left is not None:
                left += filled[1]
        write_audit(
            work / names["audit"], course, results, [course_path, grades_path, *(s.path for s in more)], students,
            (drafts_path, drafts) if drafts else None, filled,
        )  # fmt: skip
        return _install(work, out, list(names.values()))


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


def _sections(args) -> list[Section]:
    return [Section(name, Path(path)) for name, path in args.section]


def _draft(args) -> None:
    course, _, results = load(args.course, args.grades, more=_sections(args))
    if args.out.exists():
        raise FileExistsError  # before the slow part
    print("Writing suggestions on this computer. This can take a few minutes.", file=sys.stderr)
    with LocalModel(args.model, args.engine) as local:
        rows, dropped = suggest(places(course, results), local.ask)
    write_drafts(args.out, rows, fingerprint(course, results), args.model.name)
    if dropped:
        print(f"note: no usable suggestion for: {', '.join(dropped)}", file=sys.stderr)


def read_files(specification: Path, papers: list[Path], given: dict[Path, str] | None = None) -> tuple[Specification, list[Question]]:
    """given: the assessment of a paper, when the instructor said which it is."""
    spec, given = read_specification(specification), given or {}
    names, codes = [a.name for a in spec.assessments], [c.code for c in spec.clos if c.code]
    questions, problems = [], []
    for path in papers:
        try:
            said = given.get(path)
            found = read_questions(path, [said] if said else names, codes)
            questions += [replace(q, assessment=said) for q in found] if said else found
        except InputError as e:
            problems += e.problems
    if problems:
        raise InputError(problems)
    return spec, repeated(questions)


def _read(args) -> None:
    if args.out.exists():
        raise FileExistsError  # before the slow part
    spec, questions = read_files(args.specification, args.questions)
    model = args.model.name if args.model else None
    if args.model and questions and any(c.code for c in spec.clos):
        print("Linking questions to outcomes on this computer. This can take a few minutes.", file=sys.stderr)
        with LocalModel(args.model, args.engine) as local:
            try:
                questions = propose(questions, spec.clos, local.link)
            except Interrupted as e:  # what was finished is still useful
                questions = e.questions
                print(f"note: {e} No outcome was proposed for {len(e.left)} questions.", file=sys.stderr)
    items = write_check(args.out, spec, questions, model)

    def note(text: str) -> None:
        print(f"note: {text}", file=sys.stderr)

    for what, found in (("outcomes", spec.clos), ("assessment activities", spec.assessments)):
        if not found:
            note(f"no table of {what} was found in {args.specification.name}. Fill in that sheet yourself.")
    note(f"found {len(spec.clos)} outcomes, {len(spec.assessments)} assessments and {len(questions)} questions.")
    note(f"{sum(not q.outcome for q in items)} of {len(items)} lines have no outcome yet: choose it in the Questions sheet.")
    print('Mateen can be wrong. Compare every sheet with your own files, then type "yes" where asked.', file=sys.stderr)


def _template(args) -> None:
    course = load_course(args.course)
    if args.out.exists():
        raise FileExistsError
    students, notes = load_roster(args.students, course) if args.students else ([], [])
    write_template(args.out, course, students, args.arabic)
    for note in notes:
        print(f"note: {note}", file=sys.stderr)


def _boxes(args) -> None:
    from .photos import write_boxes  # loads the image library, which the other commands do not need

    count = write_boxes(args.out, args.grades, load_course(args.course), args.assessment)
    print(f"note: {count} boxes. The file shows names: keep it, and give each student only their own.", file=sys.stderr)


def _photos(args) -> None:
    from .photos import Reader, read_photos

    course = load_course(args.course)
    reader = Reader(args.reader)
    for note in read_photos(args.grades, course, args.assessment, args.photos, reader, args.digits, args.out):
        print(f"note: {note}", file=sys.stderr)
    print('Now compare each row of the Photos sheet with its picture, and type "yes" beside it.', file=sys.stderr)


MAKERS = {"read": _read, "template": _template, "draft": _draft, "boxes": _boxes, "photos": _photos}


def _new_file(args) -> int:
    """read, template, boxes, photos and draft: each creates one file and never replaces one."""
    out = args.out
    try:
        ending = ".docx" if args.command == "boxes" else ".xlsx"
        if out.suffix.lower() != ending:
            raise InputError([f"{out.name}: the file name must end in {ending}."])
        MAKERS[args.command](args)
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
    cmd.add_argument("course", type=Path, help="course.toml, or the .xlsx made by mateen read")
    cmd.add_argument("grades", type=Path, help='grades.xlsx with a "Grades" sheet')
    cmd.add_argument("--out", type=Path, required=True, help="output folder")
    cmd.add_argument("--drafts", type=Path, help="reviewed drafts.xlsx; only accepted rows are used")
    cmd.add_argument("--form", type=Path, help="empty copy of the official course report form TP-154 (.docx), to fill in as well")
    cmd = commands.add_parser("read", help="read a specification and question papers into a file you check")
    cmd.add_argument("specification", type=Path, help="course specification (.docx or .pdf)")
    cmd.add_argument("questions", type=Path, nargs="*", help="question papers (.docx or .pdf), one file per assessment or one for all")
    cmd.add_argument("--model", type=Path, help="model file (.gguf), to propose each question's outcome")
    cmd.add_argument("--engine", default="llama-server", help="path of llama-server, if not on PATH")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to check")
    cmd = commands.add_parser("template", help="write an empty grades.xlsx for a course file")
    cmd.add_argument("--arabic", action="store_true", help="write its headings, words and guide in Arabic")
    cmd.add_argument("course", type=Path, help="course.toml, or the .xlsx made by mateen read")
    cmd.add_argument("--students", type=Path, help="your own student list (.xlsx), to fill in the rows")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to create")
    cmd = commands.add_parser("boxes", help="print a mark box for each student's paper")
    cmd.add_argument("course", type=Path, help="course.toml, or the .xlsx made by mateen read")
    cmd.add_argument("grades", type=Path, help="grades.xlsx made by mateen template")
    cmd.add_argument("--assessment", required=True, help="assessment id in the course file")
    cmd.add_argument("--out", type=Path, required=True, help="new .docx file to create")
    cmd = commands.add_parser("photos", help="read marks from photos of the printed boxes")
    cmd.add_argument("course", type=Path, help="course.toml, or the .xlsx made by mateen read")
    cmd.add_argument("grades", type=Path, help="grades.xlsx made by mateen template")
    cmd.add_argument("photos", type=Path, help="folder of photos")
    cmd.add_argument("--assessment", required=True, help="assessment id in the course file")
    cmd.add_argument("--digits", required=True, choices=("arabic", "western"), help="arabic: ١٢٣, western: 123")
    cmd.add_argument("--reader", type=Path, required=True, help="mark reader file (.onnx)")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to check")
    cmd = commands.add_parser("draft", help="suggest report wording with a model on this computer")
    cmd.add_argument("course", type=Path, help="course.toml, or the .xlsx made by mateen read")
    cmd.add_argument("grades", type=Path, help='grades.xlsx with a "Grades" sheet')
    cmd.add_argument("--model", type=Path, required=True, help="model file (.gguf)")
    cmd.add_argument("--engine", default="llama-server", help="path of llama-server, if not on PATH")
    cmd.add_argument("--out", type=Path, required=True, help="new .xlsx file to review")
    for name in ("build", "draft"):
        commands.choices[name].add_argument(
            "--section", nargs=2, action="append", default=[], metavar=("NAME", "GRADES"), help="another section of the course and its grade file. Repeat it for each one"
        )
    args = parser.parse_args(argv)
    if args.command != "build":
        return _new_file(args)
    try:
        written = build(args.course, args.grades, args.out, args.drafts, form=args.form, left=(left := []), more=_sections(args))
        course, students, _ = load(args.course, args.grades, lambda text: None, _sections(args))
        close = close_calls(course, students)
    except InputError as e:
        return _report_problems(e)
    except OSError as e:
        print(
            f"Could not write the output: {e}\n"
            "Close any output file that is open, then run again. Earlier files were kept.",
            file=sys.stderr,
        )
        return 1
    for code, call in close.items():
        if call.student:
            print(f"note: Outcome {code}: one student more or fewer would change whether its target is met.", file=sys.stderr)
        if call.items:
            print(f"note: Outcome {code}: check the link of {', '.join(call.items)}. Without it the verdict would be another.", file=sys.stderr)
    for path in written:
        print(path)
    if left:
        print(f"note: marked in yellow in the form, for you to complete: {', '.join(left)}", file=sys.stderr)
    others = sorted(
        p.name for p in args.out.glob("*.docx") if p not in written and not p.name.startswith("~$")
    )
    if others:
        print(f"note: not updated by this run: {', '.join(others)}", file=sys.stderr)
    return 0
