"""Read and validate the course file and the grade workbook.

Messages name the file and the cell or field, never a student key.
"""

import re
import tomllib
from collections import Counter
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from .check import read_check
from .files import TooLarge, open_book
from .model import (
    ABSENT,
    DOMAINS,
    EXCUSED,
    NOT_CHOSEN,
    STATUSES,
    Assessment,
    Clo,
    Course,
    InputError,
    Item,
    LastResult,
    PreviousAction,
    ReportFacts,
    Student,
    Topic,
)
from .words import HEADS, SHEETS, away, marks_sheet, same, state

PHOTOS = "Photos"  # written by mateen photos; every paper in it must be checked
CHECKED_COLUMN = 6
HEADINGS = tuple(HEADS)  # the last two are optional
COURSE_FIELDS = (
    "code", "title", "program", "department", "college", "institution",
    "academic_year", "semester", "instructor", "coordinator", "section",
)  # fmt: skip


def number(value) -> Fraction | None:
    """Exact value of a finite number, or None for anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        # Excel keeps 15 digits, so 0.7999999999999999 left over from a sum means 0.8.
        return Fraction(format(value, ".15g") if isinstance(value, float) else str(value))
    except ValueError:  # nan, inf
        return None


class _Reader:
    """Pulls typed fields out of a TOML table, collecting problems."""

    def __init__(self, file: str):
        self.file = file
        self.problems: list[str] = []

    def add(self, message: str) -> None:
        self.problems.append(f"{self.file}: {message}")

    def table(self, data: dict, name: str) -> dict | None:
        value = data.get(name)
        if isinstance(value, dict):
            return value
        self.add(f"section [{name}] is missing.")
        return None

    def tables(self, data: dict, name: str) -> list[dict]:
        value = data.get(name)
        if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
            return value
        self.add(f"at least one [[{name}]] entry is required.")
        return []

    def text(self, table: dict, field: str, where: str) -> str:
        value = table.get(field)
        if isinstance(value, str) and re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
            self.add(f'{where}: "{field}" contains a hidden control character. Retype the text.')
            return ""
        if isinstance(value, str) and value.strip():
            return value.strip()
        self.add(f'{where}: "{field}" must be text in quotes.')
        return ""

    def number(self, table: dict, field: str, where: str, low, high=None, low_ok=False) -> Fraction:
        value = number(table.get(field))
        if (
            value is None
            or value < low
            or (value == low and not low_ok)
            or (high is not None and value > high)
        ):
            limit = f"{'at least' if low_ok else 'above'} {low}"
            if high is not None:
                limit += f" and at most {high}"
            self.add(f'{where}: "{field}" must be a number {limit}.')
            return Fraction(0)
        return value

    def unique(self, values: list[str], what: str) -> None:
        """Case is ignored because Excel formulas ignore it when comparing text."""
        for folded, count in Counter(v.casefold() for v in values).items():
            if folded and count > 1:
                used = ", ".join(sorted({v for v in values if v.casefold() == folded}))
                self.add(f'{what} "{used}" is used {count} times (capital letters do not count).')


def _report_facts(r: _Reader, data: dict) -> ReportFacts:
    """The optional [report] table, and what the instructor says about the last offering and the topics."""
    given = r.table(data, "report") if "report" in data else None
    given = given or {}
    known = ("location", "sections", "date", "first_offering", "student_evaluation")
    for field in given:
        if field not in known:  # a typing mistake would otherwise leave a gap in the report unnoticed
            r.add(f'[report]: "{field}" is not known. Use: {", ".join(known)}.')
    texts = {f: r.text(given, f, "[report]") for f in ("location", "student_evaluation") if f in given}
    sections, day, first = given.get("sections"), given.get("date"), given.get("first_offering", False)
    if "sections" in given and (type(sections) is not int or sections < 1):
        r.add('[report]: "sections" must be a whole number, 1 or more.')
    if "date" in given and (not isinstance(day, date) or isinstance(day, datetime)):
        r.add('[report]: "date" must be written like 2026-12-24, without quotes.')
    if not isinstance(first, bool):
        r.add('[report]: "first_offering" must be true or false, without quotes.')

    actions = []
    for i, t in enumerate(r.tables(data, "previous_actions") if "previous_actions" in data else [], 1):
        where = f"previous action {i}"
        actions.append(
            PreviousAction(
                r.text(t, "action", where),
                r.number(t, "achieved", where, 0, 1, low_ok=True),
                r.text(t, "comment", where) if "comment" in t else None,
            )
        )
    results = []
    for i, t in enumerate(r.tables(data, "last_results") if "last_results" in data else [], 1):
        where = f"last result {i}"
        shares = {f: r.number(t, f, where, 0, 1, low_ok=True) for f in ("target", "actual", "threshold") if f in t}
        results.append(LastResult(r.text(t, "code", where), r.text(t, "text", where), **shares))
    r.unique([x.code for x in results], "last result")
    topics = []
    for i, t in enumerate(r.tables(data, "topics") if "topics" in data else [], 1):
        where = f"topic {i}"
        if not isinstance(covered := t.get("covered"), bool | None):
            r.add(f'{where}: "covered" must be true or false, without quotes.')
        topics.append(Topic(r.text(t, "topic", where), covered, *(r.text(t, f, where) if f in t else None for f in ("reason", "impact", "instead"))))
    if first is True and actions:
        r.add('[report]: "first_offering" is true, so there can be no [[previous_actions]]. Remove one of them.')
    return ReportFacts(**texts, sections=sections, date=day, first_offering=first, previous_actions=tuple(actions),
                       last_results=tuple(results), topics=tuple(topics))  # fmt: skip


def load_course(path: Path) -> Course:
    """From course.toml, or from the workbook that mateen read made and the instructor checked."""
    path = Path(path)
    return _course(read_check(path) if path.suffix.lower() == ".xlsx" else _toml(path), path.name)


def _toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    except OSError:
        raise InputError([f"{path.name}: the file cannot be opened."]) from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise InputError([f"{path.name}: not a valid TOML file ({e})."]) from None


def _course(data: dict, file: str) -> Course:
    r = _Reader(file)
    course = r.table(data, "course")
    identity = {f: r.text(course, f, "[course]") for f in COURSE_FIELDS} if course is not None else {}
    policy = r.table(data, "policy")
    threshold, source = Fraction(0), ""
    if policy is not None:
        threshold = r.number(policy, "mastery_threshold", "[policy]", 0, 1)
        source = r.text(policy, "source", "[policy]")

    assessments = []
    for i, t in enumerate(r.tables(data, "assessments"), 1):
        where = f"assessment {t.get('id', i)}"
        assessments.append(
            Assessment(
                r.text(t, "id", where),
                r.text(t, "name", where),
                r.number(t, "weight", where, 0, 100),
                r.number(t, "counts", where, 0) if "counts" in t else None,
            )
        )
    clos = []
    for i, t in enumerate(r.tables(data, "clos"), 1):
        where = f"CLO {t.get('code', i)}"
        domain = r.text(t, "domain", where)
        if domain and domain not in DOMAINS:
            r.add(f'{where}: "domain" must be one of {", ".join(DOMAINS)}.')
        target = r.number(t, "target", where, 0, 1) if "target" in t else None
        standard = r.text(t, "standard", where) if "standard" in t else None
        clos.append(
            Clo(r.text(t, "code", where), domain, r.text(t, "text", where), r.text(t, "plo", where),
                target, standard)
        )  # fmt: skip
    items = []
    for i, t in enumerate(r.tables(data, "items"), 1):
        where = f"item {t.get('id', i)}"
        items.append(
            Item(
                r.text(t, "id", where),
                r.text(t, "assessment", where),
                r.number(t, "max", where, 0),
                r.text(t, "clo", where),
            )
        )

    report = _report_facts(r, data)

    r.unique([a.id for a in assessments], "assessment id")
    r.unique([c.code for c in clos], "CLO code")
    r.unique([i.id for i in items], "item id")
    taken = {*HEADINGS, *(total_heading(a).casefold() for a in assessments)}
    for i in items:
        if i.id.casefold() in taken:
            r.add(f'item id "{i.id}" is reserved: the grade sheet uses it as a heading.')
    total = sum(a.weight for a in assessments)
    if assessments and total != 100:
        r.add(f"assessment weights add up to {float(total):g}, not 100.")
    for name, known, used in (
        ("assessment", {a.id for a in assessments}, {i.assessment for i in items}),
        ("clo", {c.code for c in clos}, {i.clo for i in items}),
    ):
        for i in items:
            ref = getattr(i, name)
            if ref and ref not in known:
                r.add(f'item {i.id}: {name} "{ref}" is not defined.')
        for missing in sorted(known - used - {""}):
            r.add(f'{name} "{missing}" has no items, so it cannot be measured.')

    if not r.problems:
        assessments = [_counting(r, a, [i.max for i in items if i.assessment == a.id]) for a in assessments]
    if r.problems:
        raise InputError(r.problems)
    return Course(
        **identity,
        threshold=threshold,
        threshold_source=source,
        assessments=tuple(assessments),
        clos=tuple(clos),
        items=tuple(items),
        report=report,
    )


def _counting(r: _Reader, a: Assessment, marks: list[Fraction]) -> Assessment:
    """The paper with the marks it counts, or with None when all of them count."""
    if a.counts is None or a.counts == sum(marks):
        return replace(a, counts=None)
    if a.counts > sum(marks):
        r.add(f"assessment {a.id}: it counts {plain(a.counts)} marks, but its questions carry only {plain(sum(marks))}.")
        return a
    left, sums = sum(marks) - a.counts, {Fraction(0)}
    for m in marks:
        sums |= {s + m for s in sums if s + m <= left}
    if left not in sums:
        r.add(f"assessment {a.id}: it counts {plain(a.counts)} of {plain(sum(marks))} marks, but no questions make up the {plain(left)} left out. Check the marks.")
    return a


def full_marks(course: Course, assessment: Assessment) -> Fraction:
    """The highest mark a student can get in it."""
    return assessment.counts or sum(i.max for i in course.items if i.assessment == assessment.id)


def blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def plain(value: Fraction) -> str:
    """A mark as an instructor writes it: 40 or 7.5."""
    return f"{float(value):.15g}"


def total_heading(assessment: Assessment) -> str:
    return f"{assessment.id} total"


def arabic_total(assessment: Assessment) -> str:
    return f"مجموع {assessment.id}"


def heading(value, course: Course) -> str:
    """The name that a heading goes by, whichever language it is in."""
    text = "" if blank(value) else str(value).strip()
    known = {same(ar): en for en, ar in HEADS.items()} | {same(arabic_total(a)): total_heading(a) for a in course.assessments}
    return text if text in {i.id for i in course.items} else known.get(same(text), text)


def _total_problem(cell, assessment: Assessment, course: Course, scores: dict) -> str | None:
    """What is wrong with an optional total. It is only a check; results never use it."""
    if blank(cell.value):
        return None
    if cell.data_type == "f":
        return "contains a formula. Paste the value instead."
    items = [i for i in course.items if i.assessment == assessment.id]
    total, most = number(cell.value), full_marks(course, assessment)
    if total is None or "%" in cell.number_format:
        return "the total must be a plain number, or blank."
    if not 0 <= total <= most:
        return f"the total must be between 0 and {plain(most)}."
    marks = [scores.get(i.id) for i in items]
    if None in marks or EXCUSED in marks:  # already reported, or the paper has no full total
        return None
    added = sum((m for m in marks if m not in (ABSENT, NOT_CHOSEN)), Fraction(0))
    if added != total:
        return f"the marks add up to {plain(added)} but the total says {plain(total)}. Check the marks and the total."
    return None


def _left_out(course: Course, cells: dict) -> set[str]:
    """Empty cells that can only be the questions a student left out, as the paper allows: together just those marks."""
    out = set()
    for a in course.assessments:
        items = [i for i in course.items if i.assessment == a.id] if a.counts else []
        empty = [i for i in items if blank(cells[i.id].value)]
        said = [i for i in items if away(cells[i.id].value) == NOT_CHOSEN]
        if empty and len(empty) + len(said) < len(items) and sum(i.max for i in empty + said) == sum(i.max for i in items) - a.counts:
            out |= {i.id for i in empty}
    return out


def _choice_problem(course: Course, a: Assessment, scores: dict) -> str | None:
    """A student who answered more, or fewer, of the questions than a paper with a choice counts."""
    items = [i for i in course.items if i.assessment == a.id] if a.counts else []
    if any(i.id not in scores for i in items) or all(scores[i.id] in (ABSENT, EXCUSED) for i in items):
        return None  # already reported, or did not sit it
    carried = sum(i.max for i in items if scores[i.id] != NOT_CHOSEN)
    if carried == a.counts:
        return None
    todo = f'Write "{NOT_CHOSEN}" for what does not count.' if carried > a.counts else "Write 0 for a question that was due and not answered."
    return f"this paper counts {plain(a.counts)} marks, but the questions of this student carry {plain(carried)}. {todo}"


def header(cells, course: Course, file: str, sheet: str = SHEETS[0]) -> dict[str, int]:
    """Map each expected column name to its position.

    An unexpected heading is reported by cell only: it may be a student's name or ID.
    """
    names = [heading(c.value, course) for c in cells]
    expected = [*HEADINGS[:2], *(i.id for i in course.items)]
    if "student_key" not in names:
        raise InputError(
            [f'{file} {sheet}: row 1 must hold the headings: student_key, status, then the item ids.']
        )
    allowed = [*expected, *HEADINGS[2:], *(total_heading(a) for a in course.assessments)]
    counts = Counter(n for n in names if n)
    problems = [f'{file}: column "{n}" is missing.' for n in expected if n not in counts]
    problems += [
        f"{file} {sheet}!{c.coordinate}: this heading is not in the course file. "
        "Remove the column, or add it as an item."
        for c, n in zip(cells, names, strict=True)
        if n and n not in allowed
    ]
    problems += [f'{file}: column "{n}" appears more than once.' for n in allowed if counts[n] > 1]
    if problems:
        raise InputError(problems)
    return {n: i for i, n in enumerate(names) if n}


def personal(key: str) -> bool:
    """A name, an address or a university number, not a code."""
    return bool(re.fullmatch(r"\D{0,2}\d{7,}", key)) or "@" in key or sum(len(w) > 1 and w.isalpha() for w in re.split(r"[\s.,_]+", key)) > 1


def load_grades(path: Path, course: Course) -> tuple[list[Student], list[str]]:
    path = Path(path)
    try:
        wb = open_book(path)  # formulas stay visible so they can be rejected
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as an .xlsx workbook."]) from None
    sheet = marks_sheet(wb.sheetnames)
    if not sheet:
        raise InputError([f'{path.name}: sheet "{SHEETS[0]}" is missing.'])
    rows = list(wb[sheet].iter_rows())
    columns = header(rows[0] if rows else [], course, path.name, sheet)

    problems: list[str] = []
    warnings: list[str] = []
    students: list[Student] = []
    seen: dict[str, str] = {}
    maxima = {i.id: i.max for i in course.items}
    chosen_from = {i.id for a in course.assessments if a.counts for i in course.items if i.assessment == a.id}
    unchosen = 0

    def problem(cell, message: str) -> None:
        problems.append(f"{path.name} {sheet}!{cell.coordinate}: {message}")

    for cells in rows[1:]:
        if all(blank(c.value) for c in cells):
            continue
        key_cell, status_cell = cells[columns["student_key"]], cells[columns["status"]]

        key = "" if blank(key_cell.value) else str(key_cell.value).strip()
        if not key:
            problem(key_cell, "student_key is empty.")
        elif key_cell.data_type == "f":
            problem(key_cell, "contains a formula. Paste the value instead.")
        elif key in seen:
            problem(key_cell, f"same student_key as {seen[key]}.")
        else:
            seen[key] = key_cell.coordinate
            if personal(key):
                warnings.append(
                    f"{path.name} {sheet}!{key_cell.coordinate}: this student_key looks like a name or a university number. "
                    f'The matrix shows "row {key_cell.row}" instead.'
                )

        status = state(status_cell.value)
        if status is None:
            problem(status_cell, f"status must be one of {', '.join(STATUSES)}.")
            continue

        scores: dict[str, Fraction | str] = {}
        if status == "active":
            left = _left_out(course, {i: cells[columns[i]] for i in maxima})
            unchosen += len(left)
            for item, top in maxima.items():
                cell = cells[columns[item]]
                value = cell.value
                word = away(value)
                mark = number(value)
                if item in left or word == NOT_CHOSEN and item in chosen_from:
                    scores[item] = NOT_CHOSEN
                elif blank(value):
                    problem(cell, f'empty. Enter a score, "{ABSENT}" or "{EXCUSED}".')
                elif cell.data_type == "f":
                    problem(cell, "contains a formula. Paste the value instead.")
                elif mark is not None and "%" in cell.number_format:
                    problem(cell, "is formatted as a percentage. Enter the marks as a plain number.")
                elif word in (ABSENT, EXCUSED):
                    scores[item] = word
                elif mark is None:
                    problem(cell, f'must be a number, "{ABSENT}" or "{EXCUSED}".')
                elif not 0 <= mark <= top:
                    problem(cell, f"must be between 0 and {plain(top)}.")
                else:
                    scores[item] = mark
            for a in course.assessments:
                if message := _choice_problem(course, a, scores):
                    problem(cells[columns[next(i.id for i in course.items if i.assessment == a.id)]], message)
                    continue
                if total_heading(a) in columns:
                    message = _total_problem(cells[columns[total_heading(a)]], a, course, scores)
                    if message:
                        problem(cells[columns[total_heading(a)]], message)
        else:  # shown in the matrix, never counted. A remark stays in the grade file: it may name the student
            for item in maxima:
                value = cells[columns[item]].value
                word = away(value)
                if (mark := number(value)) is not None or word:
                    scores[item] = word if mark is None else mark
        students.append(Student(key, status, key_cell.row, scores))

    hidden = [s.row for s in students if s.row in wb[sheet].row_dimensions and wb[sheet].row_dimensions[s.row].hidden]
    if hidden:
        warnings.append(f"{path.name} {sheet}: hidden rows are counted too: {', '.join(map(str, hidden))}.")

    if unchosen:
        warnings.append(f"{path.name}: {unchosen} empty cell{'s were' if unchosen > 1 else ' was'} read as question{'s' * (unchosen > 1)} that the student did not choose.")
    if PHOTOS in wb.sheetnames:
        problems += [
            f'{path.name} {PHOTOS}!{c[CHECKED_COLUMN - 1].coordinate}: compare the marks with the picture, then type "yes".'
            for c in wb[PHOTOS].iter_rows(min_row=2, max_col=CHECKED_COLUMN)
            if not blank(c[0].value) and str(c[CHECKED_COLUMN - 1].value).strip().lower() != "yes"
        ]
    if not students and not problems:
        problems.append(f"{path.name}: sheet {sheet} has no students.")
    if problems:
        raise InputError(problems)
    return students, warnings


def item_columns(path: Path) -> tuple[str, dict[str, str]]:
    """The sheet of a grade file that already loaded cleanly, and the column letter of each heading."""
    wb = open_book(path)
    sheet = marks_sheet(wb.sheetnames)
    return sheet, {str(c.value).strip(): c.column_letter for c in wb[sheet][1] if not blank(c.value)}


def photo_papers(path: Path) -> list[dict]:
    """Which assessments were read from photos, how many papers, and by which reader."""
    wb = open_book(path)
    if PHOTOS not in wb.sheetnames:
        return []
    rows = wb[PHOTOS].iter_rows(min_row=2, max_col=7, values_only=True)
    counts = Counter((a, reader) for _, a, reader in {(r[0], r[1], r[6]) for r in rows if not blank(r[0])})
    return [{"assessment": a, "reader": reader, "papers": n} for (a, reader), n in sorted(counts.items())]
