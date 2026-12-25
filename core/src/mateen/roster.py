"""Read the instructor's own student list: who the students are and their assessment totals.

Only the entry sheet, a file the instructor keeps, receives names. Messages name cells, never a student.
"""

import re
import secrets
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .files import TooLarge, open_book
from .inputs import blank, number, plain
from .model import Course, InputError

NAMES = {"name", "student name", "full name", "الاسم", "اسم الطالب", "اسم الطالبه", "اسم الطالب/ه", "اسم المتدرب"}
IDS = {
    "id", "student id", "student no", "student number", "university id", "academic id",
    "الرقم الجامعي", "رقم الطالب", "رقم الطالبه", "الرقم الاكاديمي", "الرقم التدريبي",
}  # fmt: skip
HEADING_ROWS = 30  # university exports put titles above the table
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O, which look like 1 and 0
CODE = LETTERS + "23456789"


@dataclass(frozen=True)
class Listed:
    key: str
    number: str | None
    name: str | None
    totals: dict[str, Fraction]


def _same(text) -> str:
    """One spelling for headings: case, spaces, hamza, ta marbuta and alef maqsura do not matter."""
    text = re.sub(r"[\u064b-\u0652\u0640]", "", str(text)).lower()
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return " ".join(re.sub(r"[.:_]", " ", text).split())


def _text(value) -> str | None:
    if blank(value):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def _new_key(used: set[str]) -> str:
    while True:
        key = secrets.choice(LETTERS) + "".join(secrets.choice(CODE) for _ in range(4))
        if key not in used:
            used.add(key)
            return key


def _table(wb, file: str):
    for ws in wb.worksheets:
        for cells in ws.iter_rows(max_row=HEADING_ROWS):
            heads = [_same(c.value) for c in cells]
            if NAMES & set(heads) or IDS & set(heads):
                return ws, cells[0].row, heads
    raise InputError(
        [f"{file}: no column for a student name or number was found. Head it الاسم or الرقم الجامعي."]
    )


def _book(path: Path):
    try:
        return open_book(path, data_only=True)  # totals are often formulas
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError(
            [f"{path.name}: the file cannot be opened. Save it in Excel as .xlsx and try again."]
        ) from None


def student_numbers(path: Path) -> set[str]:
    """Only the numbers: names are not needed to know who is in the class."""
    ws, top, heads = _table(_book(path), path.name)
    if not IDS & set(heads):
        raise InputError([f"{path.name}: no column for a student number was found. Head it الرقم الجامعي."])
    at = next(i for i, h in enumerate(heads) if h in IDS)
    found = {code.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")) for cells in ws.iter_rows(min_row=top + 1) if (code := _text(cells[at].value))}
    if not found:
        raise InputError([f"{path.name}: the list has no students."])
    return found


def load_roster(path: Path, course: Course) -> tuple[list[Listed], list[str]]:
    """The students, each with a new random code, and notes for the instructor."""
    path = Path(path)
    wb = _book(path)
    ws, top, heads = _table(wb, path.name)
    name_at = next((i for i, h in enumerate(heads) if h in NAMES), None)
    id_at = next((i for i, h in enumerate(heads) if h in IDS), None)

    most = {a.id: sum(i.max for i in course.items if i.assessment == a.id) for a in course.assessments}
    notes, total_at = [], {}
    for a in course.assessments:
        if most[a.id] != a.weight:  # cannot tell which of the two the list uses
            notes.append(
                f'totals for "{a.name}" were not copied: its questions add up to {plain(most[a.id])} '
                f"but it counts for {plain(a.weight)}. Type them out of {plain(most[a.id])} if you want the check."
            )
            continue
        at = [i for i, h in enumerate(heads) if h in (_same(a.id), _same(a.name))]
        if len(at) == 1:
            total_at[a.id] = at[0]
        else:
            why = "no column is" if not at else "more than one column is"
            notes.append(f'totals for "{a.name}" were not copied: {why} headed "{a.name}" or "{a.id}".')

    students, problems, used, seen = [], [], set(), {}
    for cells in ws.iter_rows(min_row=top + 1):
        name = _text(cells[name_at].value) if name_at is not None else None
        code = _text(cells[id_at].value) if id_at is not None else None
        if id_at is not None and code is None:
            if name:
                notes.append(f"row {cells[0].row} was left out: it has no student number.")
            continue
        if name is None and code is None:
            continue
        if code and code in seen:
            problems.append(f"{path.name} {ws.title}!{cells[id_at].coordinate}: same number as {seen[code]}.")
            continue
        if code:
            seen[code] = cells[id_at].coordinate
        totals = {}
        for a, i in total_at.items():
            cell = cells[i]
            value = number(cell.value)
            if value is None:
                if not blank(cell.value):
                    notes.append(f"{cell.coordinate} was not copied: it is not a number.")
            elif not 0 <= value <= most[a]:
                problems.append(
                    f"{path.name} {ws.title}!{cell.coordinate}: must be between 0 and {plain(most[a])}, "
                    "the marks of its questions in the course file."
                )
            else:
                totals[a] = value
        students.append(Listed(_new_key(used), code, name, totals))
    if not students and not problems:
        problems.append(f"{path.name}: the list has no students.")
    if problems:
        raise InputError(problems)
    return students, [f"{len(students)} students were listed.", *notes]
