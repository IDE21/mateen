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
from .intake import DIGITS, LATIN, NAMED, _assessment_in, _is_title, _open, _rows
from .model import Assessment, Course, InputError, Item
from .office import BOOKS, tables_as_book
from .words import AWAY, STATES
from .words import same as _same

NAMES = {"name", "student name", "full name", "الاسم", "اسم الطالب", "اسم الطالبه", "اسم الطالب/ه", "اسم المتدرب"}
IDS = {
    "id", "student id", "student no", "student number", "university id", "academic id",
    "الرقم الجامعي", "رقم الطالب", "رقم الطالبه", "الرقم الاكاديمي", "الرقم التدريبي",
}  # fmt: skip
# The same headings with other words around them, as they stand without spaces: "Student's Name", "Reg. No.", "اسم الطالب رباعي".
NAME_LIKE = re.compile(r"(?:students?|trainee|full|candidate)?(?:full)?names?(?:of(?:the)?(?:students?|trainee))?(?:in)?(?:arabic|english)?"
                       r"|(?:الاسم|اسمالطالبه?(?:الطالبه)?|اسمالمتدربه?)(?:باللغهالعربيه|باللغهالانجليزيه|كاملا|الكامل|رباعيا?|الرباعي|ثلاثيا?|الثلاثي|(?:بال)?عربيه?|بالعربي)?")
ID_LIKE = re.compile(r"(?:students?|std|stud|university|univ|uni|academic|matric|matriculation|trainee|reg|registration|enroll?ment)(?:id|no|number|num)(?:no|number)?|id(?:no|number|num)"
                     r"|الرقم(?:الجامعي|الاكاديمي|التدريبي)(?:للطالبه?)?|رقم(?:الطالبه?|القيد|المتدربه?)(?:الجامعي)?(?:الطالبه)?")
ID_MAYBE = {"no", "number", "الرقم", "رقم"}  # often only 1, 2, 3: what stands below decides
OTHER_NUMBER = re.compile(r"phone|mobile|\btel\b|national|iqama|civil|جوال|هاتف|الوطني|السجل|الاقامه|الهويه$", re.IGNORECASE)
PERSON = re.compile(r"(?:students?|learners?|trainees?|candidates?|الطالبه?|المتدربه?|الطلاب|الطالبات)")
FIRST = {"firstname", "givenname", "givennames", "firstnames", "forename", "الاسمالاول"}
REST = re.compile(r"(?:middle|second|father'?s?|last|family|sur)name|surname|اسمالاب|اسمالعائله|العائله|اللقب|الاسمالاخير")
EXAM_WORDS = {"النصفي", "نصفي", "الفصلي", "فصلي", "منتصف", "الفصل", "النهائي", "نهائي", "midterm", "final", "quizzes", "quiz", "project"}
STATUS = {"status", "الحاله", "حاله الطالب"}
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


def _whole(text) -> str:
    """The same without spaces: a narrow column of a PDF breaks a word, or a long number, in two."""
    return _same(text).replace(" ", "")


def _among(text, words) -> bool:
    return _whole(text) in {w.replace(" ", "") for w in words}


def _said(head: str) -> list[str]:
    """A heading without spaces and signs: whole, and when it is in two languages also each of them."""
    head = _same(head)
    if (short := re.sub(r"\s*\([^)]*\)", "", head).strip()) and _among(short, NAMES | IDS):  # "Name (as in system)"
        head = short
    head = re.sub(r"[()'’`#/\-]", "", head)
    parts = [" ".join(re.findall(p, head)) for p in ("[a-z0-9]+", "[\u0621-\u064a]+")]
    return [x.replace(" ", "") for x in ([head, *parts] if all(parts) else [head])]


def _is_name(head: str) -> bool:
    return _among(head, NAMES) or any(NAME_LIKE.fullmatch(x) for x in _said(head))


def _is_id(head: str) -> bool:
    return _among(head, IDS) or any(ID_LIKE.fullmatch(x) for x in _said(head))


def _long(value) -> bool:
    return bool(re.fullmatch(r"\w{0,2}\d{4,}", _id(value) or ""))


def _id_at(ws, top: int, heads: list[str]) -> int | None:
    """The column of the students' numbers. One headed only "Number" counts when long numbers stand in it."""
    if (at := next((i for i, h in enumerate(heads) if _among(h, IDS)), None)) is not None:
        return at
    if (at := next((i for i, h in enumerate(heads) if _is_id(h)), None)) is not None:
        return at
    found = []
    for i, h in enumerate(heads):  # under any other heading: long numbers that all differ
        if OTHER_NUMBER.search(h):
            continue
        below = [c[i].value for c in ws.iter_rows(min_row=top + 1) if i < len(c) and not blank(c[i].value)]
        long = [_id(v) for v in below if _long(v)]
        if below and 2 * len(long) > len(below) and len(set(long)) == len(long) and all(len(x) > 5 for x in long):
            found.append(i)
    return next((i for i in found if _among(heads[i], ID_MAYBE)), found[0] if len(found) == 1 else None)


def _names_at(heads: list[str]) -> list[int]:
    """The column of names, or the columns when the first name and the last stand apart."""
    if (at := next((i for i, h in enumerate(heads) if _among(h, NAMES)), None)) is not None:
        return [at]
    if (first := next((i for i, h in enumerate(heads) if _among(h, FIRST)), None)) is not None:
        return [first, *(i for i, h in enumerate(heads) if REST.fullmatch(_whole(h)))]
    return ([i for i, h in enumerate(heads) if _is_name(h)] or [i for i, h in enumerate(heads) if PERSON.fullmatch(_whole(h))])[:1]


def _total_of(head: str, most: dict[str, Fraction], assessments) -> str | None:
    """The assessment whose total stands under a heading such as "Midterm (30)", unless it is out of another number."""
    text = " ".join(str(head).translate(DIGITS).split())
    text = re.sub(r"\(\s*(\d+)\s*%\s*\)$", r"(\1)", text)  # "Quizzes (10%)", whose marks may also be out of ten
    if re.search(r"%|percent|نسبه|نسبة", text, re.IGNORECASE):
        return None
    if board := re.search(r"\[Total Pts:?\s*(?:up to\s+)?(\d+(?:\.\d+)?)[^\]]*\].*$", text, re.IGNORECASE):  # Blackboard writes "[Total Pts: 30 Score] |1234"
        text = f"{text[: board.start()].strip()} ({board[1]})"
    if (dash := re.search(r"(?<!\bof)(?<!\bمن)\s[-–]?\s*(\d+(?:\.\d+)?)$", text)) and Fraction(dash[1]) in most.values():
        text = f"{text[: dash.start()]} ({dash[1]})"
    out_of = re.search(r"(?:[(\[/]|\bout of\b|(?<!\w)من)\s*/?\s*(?:max\.?|out of|من)?\s*(\d+(?:\.\d+)?)\s*(?:marks?|points?|%|درج\w+)?\s*[)\]]?\s*$", text, re.IGNORECASE)
    if out_of:
        text = text[: out_of.start()].strip()
    text = re.sub(r"\b(?:marks?|scores?)\b(?:\s+(?:of|for|in)\b)?(?:\s+the\b)?|(?<!\w)(?:درجه|درجة|درجات)(?!\w)", " ", text, flags=re.IGNORECASE).strip()
    if (part := re.sub(r"\s*\btotal\b\s*|\s*(?<!\w)مجموع(?!\w)\s*", " ", text, flags=re.IGNORECASE).strip()) and not re.search(r"final|نهائي|النهائي", part, re.IGNORECASE):
        text = part  # "Quizzes total", but "Final total" may be the grade of the course
    latin, arabic = (" ".join(re.findall(p, text)) for p in (r"[A-Za-z0-9]+", "[\u0621-\u064a]+"))
    if latin and arabic:
        text = next((a for a, b in ((latin, arabic), (arabic, latin)) if _assessment_in(a, [x.name for x in assessments])
                     and set(_same(b).split()) <= EXAM_WORDS | {"الاختبار", "اختبار", "exam", "test"}), "")  # fmt: skip
    name = _assessment_in(text, [a.name for a in assessments]) if text else ""
    found = next((a.id for a in assessments if a.name == name), None) if name and _is_title(text, name) else None
    return found if found is not None and (not out_of or Fraction(out_of[1]) == most[found]) else None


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


TOGETHER = re.compile(r"(?P<name>[^\W\d_][^\d]*?)\s*[-–/|,،(\[:]?\s*(?P<id>\d{6,12})\s*[)\]]?|(?P<id2>\d{6,12})\s*[-–/|,،:]?\s*(?P<name2>[^\W\d_][^\d]*)")


def _pull_apart(wb) -> None:
    """Where the name and the number of a student share a cell, the number goes to a column of its own. Only in memory."""
    for ws in wb.worksheets:
        for column in range(1, min(ws.max_column or 1, 40) + 1):
            cells = [c for (c,) in ws.iter_rows(min_col=column, max_col=column) if isinstance(c.value, str)]
            both = {c.row: m for c in cells if (m := TOGETHER.fullmatch(" ".join(c.value.translate(LATIN).split())))
                    and len(re.findall(r"[^\W\d_]{2,}", re.sub(r"[\u064b-\u0652]", "", m["name"] or m["name2"]))) > 1}  # not "u441000123"
            head = next((c for c in reversed(cells) if both and c.row < min(both)), None)
            if both and head is not None and (OTHER_NUMBER.search(_same(head.value)) or all((m["id"] or m["id2"]).startswith("05") for m in both.values())):
                continue  # a phone
            if len(both) < 3 or 2 * len(both) < len(cells) or head is None or "@" in "".join(c.value for c in cells):
                continue
            free = (ws.max_column or 1) + 1
            ws.cell(head.row, column).value, ws.cell(head.row, free).value = "Name", "Student ID"
            for row, m in both.items():
                ws.cell(row, column).value, ws.cell(row, free).value = m["name"] or m["name2"], m["id"] or m["id2"]
            return


def _table(wb, file: str):
    for ws in wb.worksheets:
        for cells in ws.iter_rows(max_row=HEADING_ROWS):
            heads = [_same(c.value) for c in cells]
            if any(_among(h, NAMES | IDS | FIRST) or _is_name(h) or _is_id(h) for h in heads):
                return ws, cells[0].row, heads
    for ws in wb.worksheets:  # headed only "Learner" or "الطالب", over long numbers that differ
        for cells in ws.iter_rows(max_row=HEADING_ROWS):
            heads = [_same(c.value) for c in cells]
            if any(PERSON.fullmatch(_whole(h)) for h in heads) and _id_at(ws, cells[0].row, heads) is not None:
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
    at = _id_at(ws, top, heads)
    if few or at is None:
        return few
    return sum(bool(re.fullmatch(r"\w{0,2}\d{4,}", _id(c[at].value) or "")) for c in ws.iter_rows(min_row=top + 1) if at < len(c)) >= 3


def _book(path: Path):
    if path.suffix.lower() not in BOOKS:
        wb = tables_as_book([_rows(t._tbl) for t in _open(path).tables])
        _pull_apart(wb)
        return wb
    try:
        wb = open_book(path, data_only=True)  # totals are often formulas
        _pull_apart(wb)
        return wb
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
    if (at := _id_at(ws, top, heads)) is None:
        raise InputError([f"{path.name}: no column for a student number was found. Head it الرقم الجامعي."])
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
    names_at, id_at = _names_at(heads), _id_at(ws, top, heads)
    top_cells = next(ws.iter_rows(min_row=top, max_row=top))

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
        if not at:
            at = [i for i, c in enumerate(top_cells) if i != id_at and i not in names_at and not blank(c.value) and _total_of(c.value, most, course.assessments) == a.id]
            if len(at) == 1 and any((v := number(c[at[0]].value)) is not None and not 0 <= v <= most[a.id] for c in ws.iter_rows(min_row=top + 1)):
                at = []  # the grade of the whole course, or marks out of another number
        if len(at) == 1:
            total_at[a.id] = at[0]
        else:
            why = "no column is" if not at else "more than one column is"
            notes.append(f'totals for "{a.name}" were not copied: {why} headed "{a.name}" or "{a.id}".')

    status_at = next((i for i, h in enumerate(heads) if _among(h, STATUS)), None)
    columns: dict[str, list[int]] = {}
    for i, c in enumerate(top_cells):
        if i not in (*names_at, id_at, status_at) and i not in total_at.values() and not blank(c.value):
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
        name = " ".join(x for i in names_at if (x := _text(cells[i].value))) or None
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
