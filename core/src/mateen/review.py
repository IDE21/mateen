"""Edit the check workbook from the window, one change at a time.

The workbook stays the only copy, so the instructor can go on in Excel at any point. The page sends row numbers
and texts; everything is checked here. A change to what was confirmed takes the confirmation back.
"""

import datetime
import math
import re
from collections.abc import Callable
from pathlib import Path

from openpyxl.styles import Alignment

from .check import CHECKED, COLUMNS, IDENTITY, LAST, LAST_HEADS, LAST_RESULTS, PAPER, POLICY, PROPOSED, REPORT, TOPICS, UNCLEAR, WHOLE, formulas, open_check, short_name, topics_sheet
from .files import save_over
from .intake import CHOICE, LATIN
from .matrix import put
from .model import DOMAINS

PARTS = {  # sheet, then the field in each column; None holds a formula
    "clos": ("Outcomes", ("code", "domain", "text", "plo", "target", "source", "measured")),
    "assessments": ("Assessments", ("name", "weight", None, None, "source", "counts")),
    "questions": ("Questions", ("item", "assessment", "marks", "text", "outcome", None, "note", "checked", "source")),
    "topics": (TOPICS, ("topic", "covered", "reason", "impact", "instead", "source")),
    "actions": ("Last offering", ("action", "achieved", "comment")),
}
SHARES, NUMBERS = {"target", "achieved", "mastery_threshold"}, {"weight", "marks", "sections", "counts"}
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
FIXED = {"source", "note", "checked", "measured"}  # not typed by the instructor
LONGEST = 30_000  # an Excel cell holds 32,767 characters
SETTLED = {  # what a choice answers, so its note can go
    "outcome": r"Mateen's tries gave different outcomes: [\d., ]+\.|The model gave no answer\.|Choose the outcome\."
    r"|This may not be a question of this course\.|The model stopped before this question\.|This paper may not belong to this course\. The closest outcome is [\d.]+\.",
    "marks": r"No marks found\.|Several marks found: [\d., ]+\.|Counted \d+ parts of [\d.]+ marks each\. Compare with the paper\.|The cover gives this question [\d.]+ marks\.",
}


class Refused(Exception):
    """The value cannot be stored. Nothing was changed."""


def _shown(field: str, cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if field in SHARES:
            return f"{round(value * 100, 10):.12g}%"
        return f"{_plain(field, cell):.15g}"
    return str(value).strip()


def _typed(field: str, text) -> str | float | int | None:
    if not isinstance(text, str) or len(text) > LONGEST or CONTROL.search(text):
        raise Refused
    text = text.strip()
    if not text or field not in SHARES | NUMBERS:
        return text or None
    plain = text.translate(LATIN).replace(" ", "")
    if not re.fullmatch(r"\d{1,9}(\.\d{1,9})?%?", plain):
        raise Refused
    value = float(plain.rstrip("%"))
    if field in SHARES:
        if plain.endswith("%") or value > 1:
            value = round(value / 100, 12)
        if value > 1:
            raise Refused
    return int(value) if math.isfinite(value) and value == int(value) else value


def _rows(ws, part: str) -> list[list]:
    """The cells of the rows in use."""
    fields = PARTS[part][1]
    typed = [i for i, f in enumerate(fields) if f and f not in FIXED]
    rows = ws.iter_rows(min_row=2, max_col=len(fields))
    return [r for r in rows if any(r[i].value not in (None, "") for i in typed)]


def view(path: Path) -> dict:
    """What the page shows. All values are texts."""
    wb = open_check(path)
    course = {r[0].value: r for r in wb["Course"].iter_rows(min_row=2, max_col=4) if r[0].value}
    out: dict = {
        "course": {
            f: {"value": _shown(f, course[f][2]), "source": _shown("source", course[f][3])}
            for f in (*IDENTITY, *POLICY, *REPORT, CHECKED)
            if f in course
        },
    }
    for part, (sheet, fields) in PARTS.items():
        out[part] = [
            {"row": r[0].row, **{f: _shown(f, c) for f, c in zip(fields, r, strict=True) if f}}
            for r in (_rows(wb[sheet], part) if sheet in wb.sheetnames else ())
        ]
    old = wb[LAST_RESULTS].iter_rows(min_row=2, max_col=2) if LAST_RESULTS in wb.sheetnames else ()
    out["last"] = [{"code": _shown("code", c), "text": _shown("text", t)} for c, t in old if c.value]
    for c in out["clos"]:  # unclear: how the specification says it is measured, when that names no assessment for sure
        c["unclear"] = c["measured"].removeprefix(UNCLEAR) if c["measured"].startswith(UNCLEAR) else ""
        c["measured"] = "" if c["unclear"] else c["measured"]
    names = {a["name"] for a in out["assessments"]}
    measured = {c["code"]: set(c["measured"].split("; ")) - {""} for c in out["clos"]}
    for q in out["questions"]:  # odd: the specification measures its outcome by other assessments
        q["checked"] = q["checked"].lower() == "yes"
        by = measured.get(q["outcome"], set())
        q["odd"] = bool(q["assessment"] and by and by <= names and q["assessment"] not in by)
    return out


def _edit(path: Path, work: Callable) -> None:
    path = Path(path)
    wb = open_check(path)
    if TOPICS not in wb.sheetnames:  # made by an earlier Mateen
        topics_sheet(wb)
    if (head := wb["Assessments"].cell(1, 6)).value is None:
        put(wb["Assessments"], 1, 6, COLUMNS["Assessments"][5][0], head=True)
        wb["Assessments"].column_dimensions[head.column_letter].width = COLUMNS["Assessments"][5][1]
    work(wb)
    save_over(path, wb.save)


def _row(wb, part, row) -> dict:
    """The cells of one row in use, by field."""
    if part not in PARTS or type(row) is not int:
        raise Refused
    sheet, fields = PARTS[part]
    found = next((r for r in _rows(wb[sheet], part) if r[0].row == row), None)
    if found is None:
        raise Refused
    return {f: c for f, c in zip(fields, found, strict=True) if f}


def _set(cell, value) -> None:
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # text, also when it starts with "="


def _plain(field: str | None, cell):
    """The stored value, with a weight typed as 25% in Excel turned into 25."""
    value = cell.value
    if field in NUMBERS and "%" in cell.number_format and isinstance(value, (int, float)):
        return round(value * 100, 10)
    return value


def _store(field: str | None, cell, value) -> None:
    _set(cell, value)
    if field in NUMBERS:
        cell.number_format = "General"
    elif field in SHARES:
        cell.number_format = "0%" if value is None or round(value * 100, 10) == int(round(value * 100, 10)) else "0.0##%"


def _course_cell(wb, field):
    return next((r[2] for r in wb["Course"].iter_rows(min_row=2, max_col=3) if r[0].value == field), None)


def _compare_again(wb) -> None:
    if (cell := _course_cell(wb, CHECKED)) is not None:
        _set(cell, None)


def _follow(wb, field: str, old, new) -> None:
    """A new code or name goes to its questions. new None: it is gone, and they must be confirmed again.

    When another row still has the old one, nobody knows which row a question meant: it stays and loses its yes.
    """
    if old in (None, ""):
        return
    part, own = ("clos", "code") if field == "outcome" else ("assessments", "name")
    sheet, fields = PARTS[part]
    held = [_shown(own, r[fields.index(own)]) for r in _rows(wb[sheet], part)].count(str(old).strip())
    shared = held > (1 if new is None else 0)
    for r in _rows(wb["Questions"], "questions"):
        cells = {f: c for f, c in zip(PARTS["questions"][1], r, strict=True) if f}
        if _shown(field, cells[field]) == str(old).strip():
            if not shared:
                _set(cells[field], new)
            if new is None or shared:
                _set(cells["checked"], None)


def _names(wb, part: str, field: str) -> set[str]:
    sheet, fields = PARTS[part]
    return {_shown(field, r[fields.index(field)]) for r in _rows(wb[sheet], part)}


def change(path: Path, part: str, row: int, field: str, text: str) -> None:
    def work(wb):
        if part == "course":
            cell = _course_cell(wb, field) if isinstance(field, str) else None
            value = _typed(field, text)
            if cell is None or (field in (CHECKED, "first_offering") and value not in (None, "yes")):
                raise Refused
            if field == "date" and value is not None:
                try:
                    value = datetime.date.fromisoformat(value.translate(LATIN)).isoformat()
                except ValueError:
                    raise Refused from None
            _store(field, cell, value)
            return
        cells = _row(wb, part, row)
        if field not in cells or field in FIXED:
            raise Refused
        value, old = _typed(field, text), _plain(field, cells[field])
        allowed = {
            ("clos", "domain"): lambda: set(DOMAINS),
            ("topics", "covered"): lambda: {"yes", "no"},
            ("questions", "outcome"): lambda: _names(wb, "clos", "code"),
            ("questions", "assessment"): lambda: _names(wb, "assessments", "name"),
        }.get((part, field))
        if allowed and value is not None and value not in allowed():
            raise Refused
        if value == old:
            return
        if value is not None and (part, field) in (("clos", "code"), ("assessments", "name")):
            others = _names(wb, part, field) - {_shown(field, cells[field])}
            if str(value).casefold() in {o.casefold() for o in others}:
                raise Refused  # its questions would mix with those of the other row
        _store(field, cells[field], value)
        if part == "questions" and field != "item":
            _set(cells["checked"], None)
            if field in SETTLED and value is not None:
                _set(cells["note"], re.sub(SETTLED[field], "", _shown("note", cells["note"])).strip() or None)
        if part == "assessments" and field == "counts" and value is not None:
            for r in _rows(wb["Questions"], "questions"):
                if _shown("", r[1]) == _shown("name", cells["name"]):
                    _set(r[6], re.sub(rf"{re.escape(CHOICE)}(?: The paper's total is [\d.]+ marks\.)?", "", _shown("note", r[6])).strip() or None)
        if part in ("clos", "assessments") and field not in ("target", "counts"):
            _compare_again(wb)
        if part == "clos" and field == "code":
            _follow(wb, "outcome", old, value)
        if part == "clos" and field == "text":
            code = _shown("code", cells["code"])
            for r in _rows(wb["Questions"], "questions"):
                if code and _shown("outcome", r[4]) == code:
                    _set(r[7], None)
        if part == "assessments" and field == "name":
            _follow(wb, "assessment", old, value)
            for r in _rows(wb["Outcomes"], "clos"):
                lines = _shown("measured", r[6]).split("; ")
                if old and value and old in lines:
                    _set(r[6], "; ".join(value if n == old else n for n in lines))

    _edit(path, work)


def _plain_row(part: str, cells) -> list:
    return [_plain(f, c) for f, c in zip(PARTS[part][1], cells, strict=True)]


def _rewrite(ws, part: str, rows: list[list]) -> None:
    """Write the rows from the top again, so that formulas and lists stay in step."""
    if len(rows) > LAST - 1:
        raise Refused
    width = len(PARTS[part][1])
    for n in range(2, max(ws.max_row, len(rows) + 1) + 1):
        values = rows[n - 2] if n - 2 < len(rows) else [None] * width
        for col, value in enumerate(values, 1):
            cell = ws.cell(n, col)
            _store(PARTS[part][1][col - 1], cell, value)
            if n - 2 < len(rows):
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        if n - 2 < len(rows):
            for col, formula in formulas(ws.title, n).items():
                put(ws, n, col, formula, formula=True)


def _free(name: str, taken: set[str]) -> str:
    taken, n, out = {t.casefold() for t in taken}, 1, name
    while out.casefold() in taken:
        n += 1
        out = f"{name}_{n}"
    return out


def add(path: Path, part: str, row: int | None = None) -> None:
    """A new row at the end; for a question's row, two parts in its place, each still without marks and outcome."""

    def work(wb):
        if part not in PARTS:
            raise Refused
        sheet, fields = PARTS[part]
        ws = wb[sheet]
        rows = [_plain_row(part, r) for r in _rows(ws, part)]

        def new(**values) -> list:
            return [values.get(f) if f else None for f in fields]

        if row is not None:
            if part != "questions":
                raise Refused
            cells = _row(wb, part, row)
            at = [r[0].row for r in _rows(ws, part)].index(row)
            item, taken = _shown("item", cells["item"]) or "question", _names(wb, part, "item")
            marks = _shown("marks", cells["marks"])
            note = f"Split from {item}, {marks} marks." if marks else f"Split from {item}."
            parts = []
            for letter in "ab":
                name = _free(f"{item}_{letter}", taken)
                taken.add(name)
                parts.append(new(item=name, assessment=cells["assessment"].value, text=cells["text"].value,
                                 note=note, source=cells["source"].value))  # fmt: skip
            rows[at : at + 1] = parts
        elif part == "clos":
            rows.append(new(domain=DOMAINS[0]))
        elif part == "assessments":
            rows.append(new(name=_free("New assessment", _names(wb, part, "name"))))
        elif part == "questions":
            rows.append(new(item=_free("new_question", _names(wb, part, "item"))))
        elif part == "topics":  # one that is covered needs no line
            rows.append(new(topic=_free("New topic", _names(wb, part, "topic")), covered="no"))
        else:
            rows.append(new(action=_free("New action", _names(wb, part, "action"))))
        if part in ("clos", "assessments"):
            _compare_again(wb)
        _rewrite(ws, part, rows)

    _edit(path, work)


def remove(path: Path, part: str, row: int) -> None:
    def work(wb):
        cells = _row(wb, part, row)
        if part == "clos":
            _follow(wb, "outcome", cells["code"].value, None)
        if part == "assessments":
            _follow(wb, "assessment", cells["name"].value, None)
        if part in ("clos", "assessments"):
            _compare_again(wb)
        ws = wb[PARTS[part][0]]
        _rewrite(ws, part, [_plain_row(part, r) for r in _rows(ws, part) if r[0].row != row])

    _edit(path, work)


def targets(path: Path, text: str) -> None:
    """The same target for every outcome."""

    def work(wb):
        value = _typed("target", text)
        if value is None:
            raise Refused
        for cells in _rows(wb["Outcomes"], "clos"):
            _store("target", dict(zip(PARTS["clos"][1], cells, strict=True))["target"], value)

    _edit(path, work)


def cover_rest(path: Path) -> None:
    """Every topic that nothing was said about was covered. Without a list, one line says it of the whole course."""

    def work(wb):
        ws = wb[TOPICS]
        rows = [_plain_row("topics", r) for r in _rows(ws, "topics")] or [["All topics of the course", *[None] * 5]]
        _rewrite(ws, "topics", [[r[0], r[1] or "yes", *r[2:]] for r in rows])

    _edit(path, work)


def put_last(path: Path, last) -> int:
    """The plan and the results of the last offering, from its report. Returns how many actions are new.

    How much of each action was done is not in that report: it stays empty for the instructor. None: no comparison.
    """
    added = 0

    def work(wb):
        nonlocal added
        if LAST_RESULTS in wb.sheetnames:
            del wb[LAST_RESULTS]
        if last is None:
            return
        if (first := _course_cell(wb, "first_offering")) is not None:
            _set(first, None)
        if last.results:
            ws = wb.create_sheet(LAST_RESULTS, wb.sheetnames.index("Last offering") + 1)
            for col, (head, width) in enumerate(LAST_HEADS, 1):
                ws.column_dimensions[put(ws, 1, col, head, head=True).column_letter].width = width
            for n, r in enumerate(last.results, 2):
                for col, value in enumerate((r.code, r.text, r.target, r.actual, r.threshold), 1):
                    cell = ws.cell(n, col)
                    _set(cell, value if value is None or isinstance(value, str) else float(value))
                    cell.number_format = "@" if col < 3 else "0.0%"
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws = wb["Last offering"]
        rows = [_plain_row("actions", r) for r in _rows(ws, "actions")]
        there = {" ".join(str(r[0] or "").split()) for r in rows}
        new = [[text, None, None] for text in last.plan if text not in there]
        added = len(new)
        if new:
            _rewrite(ws, "actions", rows + new)

    _edit(path, work)
    return added


def outline(path: Path) -> dict:
    """Which course it is, the outcomes with the assessments that measure each, and the assessments with how many real questions each has."""
    seen = view(path)
    mateen = {q["assessment"] for q in seen["questions"] if q["source"].startswith(PAPER)}
    real = [q["assessment"] for q in seen["questions"] if not q["note"].startswith(WHOLE)]
    course = " ".join(" ".join(seen["course"][f]["value"] for f in ("code", "title") if f in seen["course"]).split())
    names = [a["name"] for a in seen["assessments"] if a["name"]]
    word = lambda f: seen["course"].get(f, {"value": ""})["value"]  # noqa: E731
    return {"course": course, "code": word("code"), "title": word("title"), "section": word("section"), "threshold": word("mastery_threshold"), "year": word("academic_year"),
            "outcomes": [{"code": c["code"], "text": c["text"], "by": [n for n in c["measured"].split("; ") if n in names], "in": list(dict.fromkeys(q["assessment"] for q in seen["questions"] if q["outcome"] == c["code"]))} for c in seen["clos"] if c["code"]],
            "assessments": [{"name": a["name"], "questions": real.count(a["name"]), "mateen": a["name"] in mateen} for a in seen["assessments"] if a["name"]]}  # fmt: skip


def put_exam(path: Path, assessment: str, exam: list[dict]) -> None:
    """The questions of an exam Mateen wrote, in place of the rows of its assessment. None is confirmed."""

    def work(wb):
        if not isinstance(assessment, str) or not assessment or assessment not in _names(wb, "assessments", "name"):
            raise Refused
        sheet, fields = PARTS["questions"]
        ws, codes = wb[sheet], _names(wb, "clos", "code") - {""}
        rows = [_plain_row("questions", r) for r in _rows(ws, "questions")]
        old = [n for n, r in enumerate(rows) if str(r[1] or "").strip() == assessment]
        rest = [r for n, r in enumerate(rows) if n not in old]
        taken, new = {str(r[0]) for r in rest if r[0]}, []
        for n, q in enumerate(exam, 1):
            item = _free(f"{short_name(assessment) or 'exam'}_q{n}", taken)
            taken.add(item)
            known, mark = q["outcome"] in codes, q["marks"]
            values = {"item": item, "assessment": assessment, "marks": int(mark) if mark.denominator == 1 else float(mark), "text": q["text"],
                      "outcome": q["outcome"] if known else None, "note": None if known else "Choose the outcome.", "source": q["source"]}  # fmt: skip
            new.append([values.get(f) if f else None for f in fields])
        for r in _rows(wb["Assessments"], "assessments"):
            if _shown("name", r[0]) == assessment:
                _set(r[5], None)  # it was said of the paper that stood here before
        at = old[0] if old else len(rest)
        _rewrite(ws, "questions", [*rest[:at], *new, *rest[at:]])

    _edit(path, work)


def link(path: Path, found: list[tuple[str, str, str, str]], outcomes: dict[str, str], model: str) -> None:
    """The outcomes the model proposed while the check was open: (source, text, outcome, note) of each question.

    Filled only where the instructor chose nothing, for a question and an outcome that still read as the model saw them.
    """

    def work(wb):
        now = {_shown("code", r[0]): _shown("text", r[2]) for r in _rows(wb["Outcomes"], "clos")}
        rows: dict[tuple[str, str], list] = {}
        for r in _rows(wb["Questions"], "questions"):
            rows.setdefault((_shown("source", r[8]), _shown("text", r[3])), []).append(r)
        for source, text, outcome, note in found:
            same = rows.get((source, text), [])
            if len(same) != 1 or _shown("outcome", same[0][4]) or (outcome and now.get(outcome) != outcomes.get(outcome)):
                continue
            r = same[0]
            _set(r[4], outcome or None)
            _set(r[6], f"{note} {re.sub(SETTLED['outcome'], '', _shown('note', r[6])).strip()}".strip() or None)
            _set(r[7], None)
        for cells in wb["Guide"].iter_rows(max_col=1):
            if str(cells[0].value or "").startswith(PROPOSED):
                _set(cells[0], f"{PROPOSED} {model}.")

    _edit(path, work)


def confirm(path: Path, rows: list[int]) -> None:
    """The instructor's yes. A question that still lacks something is left out."""

    def work(wb):
        if not isinstance(rows, list):
            raise Refused
        for r in _rows(wb["Questions"], "questions"):
            if r[0].row in rows and all(_shown("", c) for c in r[:5]):
                _set(r[7], "yes")

    _edit(path, work)
