"""Marks from approved bubble sheets into the grade file: first what would be written, then the writing.

A student is found by university number only. What is not sure stays out and is told.
"""

import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .check import PAPER
from .files import TooLarge, open_book, save_over
from .inputs import blank, header, number, plain
from .model import Course, InputError
from .roster import _text
from .words import SHEETS, marks_sheet, state

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


class Cannot(Exception):
    """why: a word the page has a sentence for."""

    def __init__(self, why: str, questions: tuple[int, ...] = ()):
        super().__init__(why)
        self.why, self.questions = why, list(questions)


@dataclass(frozen=True)
class Plan:
    cells: dict[str, Fraction]  # what will be written, by place in the sheet
    students: int
    missing: list[str]  # numbers the file does not have, or has twice
    inactive: list[str]
    without: int  # active students with no approved sheet
    changed: list[dict]  # marks that are there already and differ


def columns(rows: list[dict], assessment: str, marks: list[Fraction]) -> list[dict]:
    """The row of the course file for each question of the sheet, in order."""
    mine = [r for r in rows if r["assessment"] == assessment]
    by: dict[int, list[dict]] = {}
    for r in mine:
        if found := re.fullmatch(rf"{re.escape(PAPER)} (\d+)", r["source"]):
            by.setdefault(int(found[1]), []).append(r)
    if by:
        found = [by.get(n, []) for n in range(1, len(marks) + 1)]
        if any(len(f) > 1 for f in found):
            raise Cannot("split", tuple(n for n, f in enumerate(found, 1) if len(f) > 1))
        if not all(found):
            raise Cannot("count")
        items = [f[0] for f in found]
    elif len(mine) == len(marks):
        items = mine
    else:
        raise Cannot("count")
    other = tuple(n for n, (r, m) in enumerate(zip(items, marks, strict=True), 1) if not r["marks"] or Fraction(r["marks"]) != m)
    if other:
        raise Cannot("marks", other)
    return items


def _open(path: Path):
    try:
        book = open_book(path)
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as an .xlsx workbook."]) from None
    if not marks_sheet(book.sheetnames):
        raise InputError([f'{path.name}: sheet "{SHEETS[0]}" is missing.'])
    return book


def plan(path: Path, course: Course, items: list[str], papers: dict[str, list[Fraction]]) -> Plan:
    """items: the column of each question. papers: the marks of each student, by university number."""
    book = _open(path)
    rows = list(book[marks_sheet(book.sheetnames)].iter_rows())
    at = header(rows[0] if rows else [], course, path.name)
    if "student_id" not in at:
        raise Cannot("ids")
    found: dict[str, list] = {}
    for cells in rows[1:]:
        if who := _text(cells[at["student_id"]].value):
            found.setdefault(who.translate(DIGITS), []).append(cells)

    def active(cells) -> bool:
        return state(cells[at["status"]].value) == "active"

    write, missing, inactive, changed, students = {}, [], [], [], 0
    for who, marks in sorted(papers.items()):
        if len(found.get(who, [])) != 1:
            missing.append(who)
            continue
        cells = found[who][0]
        if not active(cells):
            inactive.append(who)
            continue
        students += 1
        for n, (item, mark) in enumerate(zip(items, marks, strict=True), 1):
            cell = cells[at[item]]
            if not blank(cell.value) and number(cell.value) != mark:
                old = number(cell.value)
                changed.append({"number": who, "n": n, "old": str(cell.value).strip() if old is None else plain(old), "new": plain(mark)})
            write[cell.coordinate] = mark
    done = {who for who in papers if who not in missing}
    without = sum(active(c) for who, rows in found.items() if who not in done for c in rows)
    return Plan(write, students, missing, inactive, without, changed)


def write(path: Path, plan: Plan) -> None:
    if (path.parent / f"~${path.name}").exists():
        raise PermissionError  # Excel has it, and its next save would undo this one
    book = _open(path)
    for place, mark in plan.cells.items():
        cell = book[marks_sheet(book.sheetnames)][place]
        cell.value = int(mark) if mark.denominator == 1 else float(mark)
        if "%" in cell.number_format:
            cell.number_format = "General"
    save_over(path, book.save)


def same(path: Path, plan: Plan) -> bool:
    """Everything is there already."""
    book = _open(path)
    ws = book[marks_sheet(book.sheetnames)]
    return all(number(ws[place].value) == mark for place, mark in plan.cells.items())
