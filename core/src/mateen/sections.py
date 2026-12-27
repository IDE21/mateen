"""Several sections of one course: a grade file for each, and one report for all of them.

Every student is counted once, so nobody may stand in two of the files. Messages name cells, never a student.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .files import open_book, sheet_names
from .inputs import header, load_grades, personal
from .model import Course, InputError, Student
from .roster import _id
from .transfer import DIGITS
from .words import marks_sheet

LONGEST = 20  # letters in the name of a section: it stands before every code in the matrix


@dataclass(frozen=True)
class Section:
    name: str
    path: Path


def following(name: str) -> str:
    """The name that comes after it: 02 after 01. Nothing when it does not end in a number."""
    found = re.fullmatch(r"(.*?)(\d+)", name.strip().translate(DIGITS))
    return f"{found[1]}{int(found[2]) + 1:0{len(found[2])}d}" if found else ""


def valid(name: str) -> bool:
    return bool(name.strip()) and len(name) <= LONGEST and name.isprintable()


def combine(course: Course, first: Path, more: Sequence[Section]) -> tuple[Course, list[Student], list[str]]:
    """The course as taught to all the sections, and the students of all of them, section by section."""
    if not more:
        return course, *load_grades(first, course)
    every = [Section(course.section, Path(first)), *(Section(s.name.strip(), Path(s.path)) for s in more)]
    problems, warnings, groups = [], [], []
    names = [s.name.casefold() for s in every]
    if not all(valid(s.name) for s in every[1:]) or len(set(names)) < len(names):
        problems.append("Each section needs a name of its own, such as 01 and 02.")
    given = course.report.sections
    if given and given < len(every):
        problems.append(f"The course file says {given} section{'s' * (given > 1)}, but marks of {len(every)} were given. Correct the number of sections.")
    elif given and given > len(every):
        warnings.append(f"The course file says {given} sections, but only marks of {len(every)} were given. The results are of these only.")
    if len({s.path.resolve() for s in every}) < len(every):
        raise InputError([*problems, "The same file was given for two sections. Each section has a file of its own."])
    for section in every:
        try:
            students, said = load_grades(section.path, course)
            groups.append([replace(s, section=section.name) for s in students])
            warnings += said
        except InputError as e:
            problems += e.problems
    if len(groups) == len(every):
        problems += _twice(course, every, groups)
    if problems:
        raise InputError(problems)
    together = replace(course, section=", ".join(s.name for s in every), report=replace(course.report, sections=given or len(every)))
    return together, [s for group in groups for s in group], warnings


def _twice(course: Course, every: list[Section], groups: list[list[Student]]) -> list[str]:
    """Copies of one file, and students who stand in two."""
    problems, copies = [], set()
    marks = [{(s.key, *s.scores.items()) for s in group if s.status == "active"} for group in groups]
    for i, mine in enumerate(marks):
        for j in range(i):
            if (few := min(len(mine), len(marks[j]))) and 2 * len(mine & marks[j]) >= few:  # codes are random: two sections do not agree by chance
                problems.append(f"{every[i].path.name}: most students have the same codes and marks as in {every[j].path.name}. Choose the file of the other section.")
                copies |= {i, j}
    seen: dict[str, tuple[int, str]] = {}
    for n, section in enumerate(every):
        for number, place in _numbers(section.path, course):
            where = f"{section.path.name} {marks_sheet(sheet_names(section.path))}!{place}"
            if number in seen and seen[number][0] != n and not {n, seen[number][0]} <= copies:
                problems.append(f"{where}: this student is also in {seen[number][1]}. Leave the student in one section only.")
            seen.setdefault(number, (n, where))
    return problems


def _numbers(path: Path, course: Course) -> list[tuple[str, str]]:
    """The university numbers in a file that already loaded cleanly, each with its cell."""
    book = open_book(path)
    rows = list(book[marks_sheet(book.sheetnames)].iter_rows())
    at, found = header(rows[0], course, path.name), []
    for cells in rows[1:]:
        for heading in ("student_id", "student_key"):
            cell = cells[at[heading]] if heading in at else None
            number = _id(cell.value) if cell is not None else None
            if number and (heading == "student_id" or personal(number)):
                found.append((number.translate(DIGITS).casefold(), cell.coordinate))
                break
    return found
