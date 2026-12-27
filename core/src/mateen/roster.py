"""Read the instructor's own student list: who the students are and their assessment totals.

Only the entry sheet, a file the instructor keeps, receives names. Messages name cells, never a student.
"""

import re
import secrets
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .files import TooLarge, open_book
from .inputs import blank, full_marks, number, plain
from .intake import DIGITS, NAMED, _assessment_in, _open, _rows
from .model import ABSENT, EXCUSED, NOT_CHOSEN, Assessment, Course, InputError, Item
from .office import BOOKS, tables_as_book

NAMES = {"name", "student name", "full name", "الاسم", "اسم الطالب", "اسم الطالبه", "اسم الطالب/ه", "اسم المتدرب"}
IDS = {
    "id", "student id", "student no", "student number", "university id", "academic id",
    "الرقم الجامعي", "رقم الطالب", "رقم الطالبه", "الرقم الاكاديمي", "الرقم التدريبي",
}  # fmt: skip
STATUS = {"status", "الحاله", "حاله الطالب"}
STATES = {
    "active": "active", "withdrawn": "withdrawn", "denied": "denied", "in progress": "in progress", "incomplete": "incomplete",
    "منتظم": "active", "منسحب": "withdrawn", "منسحبه": "withdrawn", "محروم": "denied", "محرومه": "denied", "مستمر": "in progress", "غير مكتمل": "incomplete",
}  # fmt: skip
AWAY = {"absent": ABSENT, "غائب": ABSENT, "غائبه": ABSENT, "غ": ABSENT, "excused": EXCUSED, "معذور": EXCUSED, "معذوره": EXCUSED,
        "not chosen": NOT_CHOSEN, "لم يختر": NOT_CHOSEN, "متروك": NOT_CHOSEN}
SUMS = {"average", "mean", "total", "max", "min", "المتوسط", "المعدل", "المجموع", "الاجمالي"}  # rows below the students
HEADING_ROWS = 30  # university exports put titles above the table
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O, which look like 1 and 0
CODE = LETTERS + "23456789"


@dataclass(frozen=True)
class Listed:
    key: str
    number: str | None
    name: str | None
    totals: dict[str, Fraction]
    status: str = ""
    marks: dict[str, Fraction | str] = field(default_factory=dict)  # by item, when the list has them


def _same(text) -> str:
    """One spelling for headings: case, spaces, hamza, ta marbuta and alef maqsura do not matter."""
    text = re.sub(r"[\u064b-\u0652\u0640]", "", str(text)).lower()
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return " ".join(re.sub(r"[.:_]", " ", text).split())


def _whole(text) -> str:
    """The same without spaces: a narrow column of a PDF breaks a word, or a long number, in two."""
    return _same(text).replace(" ", "")


def _among(text, words) -> bool:
    return _whole(text) in {w.replace(" ", "") for w in words}


def _id(value) -> str | None:
    text = _text(value)
    return text.replace(" ", "") if text and re.fullmatch(r"\d+(?: \d+)+", text) and len(text.replace(" ", "")) <= 12 else text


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
            if any(_among(h, NAMES | IDS) for h in heads):
                return ws, cells[0].row, heads
    raise InputError(
        [f"{file}: no column for a student name or number was found. Head it الاسم or الرقم الجامعي."]
    )


def is_list(wb, few: bool = False) -> bool:
    """A class list, and not the cover of an exam, which also asks for a name and a number. few: any table that names students."""
    try:
        ws, top, heads = _table(wb, "")
    except InputError:
        return False
    at = next((i for i, h in enumerate(heads) if _among(h, IDS)), None)
    if few or at is None:
        return few
    return sum(bool(re.fullmatch(r"\w{0,2}\d{4,}", _id(c[at].value) or "")) for c in ws.iter_rows(min_row=top + 1) if at < len(c)) >= 3


def _book(path: Path):
    if path.suffix.lower() not in BOOKS:
        return tables_as_book([_rows(t._tbl) for t in _open(path).tables])
    try:
        return open_book(path, data_only=True)  # totals are often formulas
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError(
            [f"{path.name}: the file cannot be opened. Save it in Excel as .xlsx and try again."]
        ) from None


def _in_place(ws, top: int, at: int, file: str) -> None:
    """Each page of a Word or PDF list has a table of its own. If its columns stand otherwise, a mark would go to another question unseen."""
    for cells in ws.iter_rows(min_row=top + 1):
        long = [bool(re.fullmatch(r"\w{0,2}\d{4,}", _id(c.value) or "")) for c in cells]
        if any(long) and not long[at]:
            raise InputError([f"{file}: in row {cells[0].row} the columns do not stand under the headings. Copy the list to Excel and choose that."])


def student_numbers(path: Path) -> set[str]:
    """Only the numbers: names are not needed to know who is in the class."""
    ws, top, heads = _table(_book(path), path.name)
    if not any(_among(h, IDS) for h in heads):
        raise InputError([f"{path.name}: no column for a student number was found. Head it الرقم الجامعي."])
    at = next(i for i, h in enumerate(heads) if _among(h, IDS))
    if Path(path).suffix.lower() not in BOOKS:
        _in_place(ws, top, at, path.name)
    found = {code.translate(DIGITS) for cells in ws.iter_rows(min_row=top + 1) if (code := _id(cells[at].value)) and re.search(r"\d", code)}
    if not found:
        raise InputError([f"{path.name}: the list has no students."])
    return found


def item_of(heading: str, assessments: list[Assessment], items: list[Item]) -> str | None:
    """The question that a column of marks is for: by its name in the course file, or by its exam and number, such as Midterm Q2."""
    own = [i.id for i in items if _whole(i.id) == _whole(heading)]
    if own:
        return own[0] if len(own) == 1 else None
    text = " ".join(str(heading).translate(DIGITS).split())
    for start in re.finditer(r"(?<!\w)(?=q|السؤال|س)", text, re.IGNORECASE):
        number = NAMED.fullmatch(text[start.start() :])
        if number and number[1] and (exam := text[: start.start()].strip(" -–:،,_/")):
            name = _assessment_in(exam, [a.name for a in assessments]) or next((a.name for a in assessments if _whole(a.name) == _whole(exam)), "")
            of = {a.id for a in assessments if a.name == name}
            label = f"q{int(number[1])}{(number[2] or '').lower()}"
            found = [i.id for i in items if i.assessment in of and (i.id.lower() == label or i.id.lower().endswith(f"_{label}"))]
            return found[0] if len(found) == 1 else None
    return None


def load_roster(path: Path, course: Course) -> tuple[list[Listed], list[str]]:
    """The students, each with a new random code, and notes for the instructor."""
    path = Path(path)
    wb = _book(path)
    ws, top, heads = _table(wb, path.name)
    name_at = next((i for i, h in enumerate(heads) if _among(h, NAMES)), None)
    id_at = next((i for i, h in enumerate(heads) if _among(h, IDS)), None)

    most = {a.id: full_marks(course, a) for a in course.assessments}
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

    status_at = next((i for i, h in enumerate(heads) if _among(h, STATUS)), None)
    top_cells = next(ws.iter_rows(min_row=top, max_row=top))
    columns: dict[str, list[int]] = {}
    for i, c in enumerate(top_cells):
        if i not in (name_at, id_at, status_at) and i not in total_at.values() and not blank(c.value):
            if item := item_of(str(c.value), list(course.assessments), list(course.items)):
                columns.setdefault(item, []).append(i)
    mark_at = {item: at[0] for item, at in columns.items() if len(at) == 1}
    limit = {i.id: i.max for i in course.items}

    def place(cell) -> str:
        """A cell of Excel by its name. A table in Word or PDF has none: its row, and the heading above."""
        return f"{path.name} {ws.title}!{cell.coordinate}" if in_excel else f"{path.name}: row {cell.row}, under {' '.join(str(top_cells[cell.column - 1].value).split())}"

    in_excel = path.suffix.lower() in BOOKS
    if not in_excel and id_at is not None:
        _in_place(ws, top, id_at, path.name)

    students, problems, used, seen = [], [], set(), {}
    for cells in ws.iter_rows(min_row=top + 1):
        name = _text(cells[name_at].value) if name_at is not None else None
        code = _id(cells[id_at].value) if id_at is not None else None
        if id_at is not None and not re.search(r"\d", code or ""):  # also the row of averages below the students
            if name or code:
                notes.append(f"row {cells[0].row} was left out: it has no student number.")
            continue
        if name is None and code is None or code is None and _whole(name) in SUMS:
            continue
        if code and code in seen:
            problems.append(f"{place(cells[id_at])}: same number as {seen[code]}.")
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
                    f"{place(cell)}: must be between 0 and {plain(most[a])}, "
                    "the marks of its questions in the course file."
                )
            else:
                totals[a] = value
        said = _whole(_text(cells[status_at].value) or "") if status_at is not None else ""
        state = next((v for k, v in STATES.items() if _whole(k) == said), "")
        if said and not state:
            notes.append(f"{cells[status_at].coordinate} was not copied: it is not a status that Mateen knows.")
        marks = {}
        for item, i in mark_at.items():
            cell = cells[i]
            value = number(cell.value)
            word = AWAY.get(_same(cell.value)) if isinstance(cell.value, str) else None
            if word:
                marks[item] = word
            elif value is None:
                if not blank(cell.value):
                    notes.append(f"{cell.coordinate} was not copied: it is not a number.")
            elif not 0 <= value <= limit[item]:
                problems.append(f"{place(cell)}: must be between 0 and {plain(limit[item])}.")
            else:
                marks[item] = value
        students.append(Listed(_new_key(used), code, name, totals, state, marks))
    if not students and not problems:
        problems.append(f"{path.name}: the list has no students.")
    if problems:
        raise InputError(problems)
    if mark_at:
        full = {a.name for a in course.assessments if all(i.id in mark_at for i in course.items if i.assessment == a.id)}
        notes = [n for n in notes if not any(n.startswith(f'totals for "{name}"') for name in full)]  # each mark is there
        notes.insert(0, f"Marks were found for {len(mark_at)} of {len(limit)} questions.")
    return students, [f"{len(students)} students were listed.", *notes]
