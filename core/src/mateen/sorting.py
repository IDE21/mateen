"""Which file is this? Known by what is in it, never by its name."""

import re
from pathlib import Path

from .drafts import SHEET as DRAFTS
from .files import sheet_names
from .form import Filled, check_form
from .words import marks_sheet
from .intake import _open, _rows, read_questions, read_specification
from .model import InputError
from .office import BOOKS, tables_as_book
from .report import BANNER
from .roster import _book, is_list
from .survey import is_survey

OLD = {".doc", ".xls", ".rtf", ".odt", ".ods", ".csv", ".docm", ".dotx"}
ACTUAL = re.compile(r"\s*(?:actual(?:\s+level)?|المستوى\s+الفعلي)\s*", re.IGNORECASE)  # only a report says how much was achieved


def kind_of(path: Path) -> str:
    """model, course, grades, drafts, form, report, specification, paper, students, survey, old, shut, other or unknown.

    A Word or PDF file that cannot be read is a paper: reading it says what is wrong.
    """
    path = Path(path)
    ending = path.suffix.lower()
    if ending == ".gguf":
        return "model"
    if ending in OLD:
        return "old"
    if ending not in {".docx", ".pdf", *BOOKS}:
        return "unknown"
    return _book_kind(path) if ending in BOOKS else _document_kind(path)


def _book_kind(path: Path) -> str:
    sheets = sheet_names(path)
    if {"Course", "Questions"} <= sheets:
        return "course"
    if sheets == {DRAFTS} or DRAFTS in sheets:
        return "drafts"
    if marks_sheet(sheets):
        return "grades"
    try:
        book = _book(path)
    except InputError:
        return "shut"  # damaged, locked or taken away
    try:
        if any(c.value and BANNER in str(c.value) for c in book.worksheets[0]["A"][:5]):
            return "other"  # the matrix that Mateen made
        if is_survey(book):
            return "survey"
        if is_list(book):
            return "students"
        doc = _open(path)
        if read_specification(path, doc).clos:
            return "specification"
        try:
            read_questions(path, [], [], doc)
            return "paper"
        except InputError:
            return "students" if is_list(book, few=True) else "other"
    except InputError:
        return "other"


def _document_kind(path: Path) -> str:
    try:
        if path.suffix.lower() == ".docx":
            try:
                check_form(path)
                return "form"
            except Filled:
                return "report"
            except InputError:
                pass
        doc = _open(path)
        tables = [_rows(t._tbl) for t in doc.tables]
        if any(ACTUAL.fullmatch(c) for rows in tables for row in rows[:3] for c in row):
            return "report"
        if read_specification(path, doc).clos:
            return "specification"
        if is_survey(tables_as_book(tables), " ".join(p.text for p in doc.paragraphs[:20])):
            return "survey"
        if is_list(tables_as_book(tables)):
            return "students"
    except InputError:
        pass
    return "paper"
