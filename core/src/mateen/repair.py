"""The cells of a grade file that stop the work, one by one, and the instructor's corrections written back into it.

What is wrong comes from inputs.load_grades alone, so that a cell is never right here and wrong there.
"""

import re
from fractions import Fraction
from pathlib import Path

from .files import open_book, save_over
from .inputs import blank, header, heading, load_grades, number, personal
from .intake import LATIN
from .model import ABSENT, EXCUSED, NOT_CHOSEN, Course, InputError
from .words import AR_AWAY, AR_STATUSES, SHEETS, away, marks_sheet, same, state

WRONG = (  # what a message says, by its kind. The first that fits
    ("empty", r"empty\. Enter a score"),
    ("range", r"must be between 0 and ([\d.]+?)\.$"),
    ("number", r"must be a number"),
    ("percent", r"is formatted as a percentage"),
    ("formula", r"contains a formula"),
    ("status", r"status must be one of"),
    ("key", r"student_key is empty|same student_key as"),
    ("total", r"the total must be|the marks add up to"),
    ("photo", r"compare the marks with the picture"),
    ("choice", r"this paper counts"),
)
MEANT = {  # what a word most likely stands for. It is offered, never written unasked
    ABSENT: ("غايب", "غائبا", "متغيب", "لم يحضر", "ما حضر", "لم تحضر", "ما حضرت", "abs", "a", "ab", "absence", "did not attend"),
    EXCUSED: ("عذر", "بعذر", "غائب بعذر", "غايب بعذر", "معذورا", "excuse", "exc"),
}


def _figure(text: str) -> Fraction | None:
    """A mark as it is typed: 7.5 or ٧٫٥ or 7,5."""
    plain = text.translate(LATIN)
    return Fraction(re.sub("[,،]", ".", plain)) if re.fullmatch(r"\d{1,6}(?:[.,،]\d{1,6})?", plain) else None


def _guess(kind: str, value: object, arabic: bool) -> str:
    """What the instructor may have meant."""
    text = str(value or "").strip()
    if kind in ("formula", "empty", "range", "key", "choice", "photo"):
        return ""
    word = same(text)
    for meant, words in MEANT.items():
        if word in {same(w) for w in words}:
            return AR_AWAY[meant] if arabic else meant
    return f"{float(figure):g}" if (figure := _figure(text)) is not None else ""


def wrong(path: Path, course: Course) -> dict:
    """cells: each with its place, student, question, what is written and what is wrong. rest: what no cell holds. fresh: no mark is written in it yet."""
    found = {"file": path.name, "cells": [], "rest": [], "fresh": False}
    try:
        load_grades(path, course)
        return found
    except InputError as e:
        problems = e.problems
    try:
        book = open_book(path)
        ws = book[marks_sheet(book.sheetnames)]
        columns = {n: name for name, n in header(next(ws.iter_rows(max_row=1)), course, path.name, ws.title).items()}
    except Exception:  # the same file could not be read above, which says why
        return found | {"rest": problems}
    arabic, items = ws.title == SHEETS[1], {i.id: i for i in course.items}
    keys = next(n for n, name in columns.items() if name == "student_key")
    found["fresh"] = all(blank(row[n]) for row in ws.iter_rows(min_row=2, values_only=True) for n, name in columns.items() if name in items and n < len(row))
    for text in problems:
        m = re.match(rf"{re.escape(path.name)} (.+?)!([A-Z]+)(\d+): (.+)$", text, re.DOTALL)
        kind = m and next((k for k, how in WRONG if re.search(how, m[4])), None)
        if not kind or m[1] not in book.sheetnames:
            found["rest"].append(text)
            continue
        cell, row = book[m[1]][m[2] + m[3]], int(m[3])
        key = "" if m[1] != ws.title or blank(ws.cell(row, keys + 1).value) else str(ws.cell(row, keys + 1).value).strip()
        name = columns.get(cell.column - 1, "") if m[1] == ws.title else ""
        most = re.search(r"between 0 and ([\d.]+?)\.$", m[4])
        value = "" if blank(cell.value) else str(cell.value).strip()
        if kind == "percent" and (share := number(cell.value)) is not None:
            value = f"{round(float(share) * 100, 6):g}%"
        found["cells"].append({
            "place": m[2] + m[3], "sheet": m[1], "row": row, "student": "" if kind == "key" or personal(key) else key, "item": name, "value": value[:60], "kind": kind,
            "most": most[1] if most else f"{float(items[name].max):g}" if name in items else "", "guess": added[1] if (added := re.search(r"the marks add up to ([\d.]+) but", m[4])) else _guess(kind, cell.value, arabic), "says": text,
        })  # fmt: skip
    return found


def _clean(cell: dict, text: str, course: Course):
    """What to write in the cell. ValueError: it would still be wrong."""
    text, kind = str(text or "").strip(), cell["kind"]
    if len(text) > 60 or kind == "choice":
        raise ValueError
    if kind == "photo":
        if text != "yes":
            raise ValueError
        return text
    if kind == "status":
        if not text or state(text) is None:
            raise ValueError
        return state(text)
    if kind == "key" or cell["item"] == "student_key":
        if not text or text.startswith("="):
            raise ValueError
        return text
    if kind == "total" and not text or cell["item"] not in {i.id for i in course.items} and not text:
        return None  # a total is only a check
    if word := away(text):
        if kind == "total" or cell["item"] not in {i.id for i in course.items} or word == NOT_CHOSEN and not _chooses(course, cell["item"]):
            raise ValueError
        return word
    value = _figure(text)
    if value is None or cell["most"] and value > Fraction(cell["most"]):
        raise ValueError
    return int(value) if value.denominator == 1 else float(value)


def _chooses(course: Course, item: str) -> bool:
    of = next(i.assessment for i in course.items if i.id == item)
    return any(a.id == of and a.counts for a in course.assessments)


def mend(path: Path, course: Course, fixes: dict) -> dict:
    """Write what is right into the cells that are wrong now, and nothing anywhere else. bad: the places whose correction cannot stand."""
    now = {f"{c['sheet']}!{c['place']}": c for c in wrong(path, course)["cells"]}
    good, bad = {}, []
    for place, text in fixes.items():
        try:
            good[place] = _clean(now[place], text, course)
        except (KeyError, ValueError):
            bad.append(place)
    if good:
        if (path.parent / f"~${path.name}").exists():
            raise PermissionError  # Excel has it, and its next save would undo this one
        book = open_book(path)
        for place, value in good.items():
            sheet, at = place.rsplit("!", 1)
            cell = book[sheet][at]
            if sheet == SHEETS[1] and isinstance(value, str) and heading(book[sheet].cell(1, cell.column).value, course) != "student_key":
                value = AR_AWAY.get(value) or AR_STATUSES.get(value, value)
            cell.value = value
            if isinstance(value, str):
                cell.data_type = "s"
            if "%" in cell.number_format:
                cell.number_format = "General"
        save_over(path, book.save)
    return {"done": len(good), "bad": bad}
