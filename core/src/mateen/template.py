"""Write an empty grade workbook whose headings match a course file."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.datavalidation import DataValidation

from .files import save_new
from .inputs import SHEET, plain, total_heading
from .matrix import fit_page, put
from .model import ABSENT, EXCUSED, NOT_CHOSEN, STATUSES, Course
from .roster import Listed

LAST_ROW = 1000  # typing checks reach this row; mateen build itself has no limit
NOTES = (
    "One row per student in the Grades sheet. Keep the headings in row 1 as they are.",
    "student_key: a random code, not a name or university ID. The matrix shows it.",
    f"status: {', '.join(STATUSES)}. Blank means active.",
    f'Scores: a plain number, "{ABSENT}" (counts as 0) or "{EXCUSED}" (left out for that student).',
    "A blank score for an active student is an error. Do not type formulas or percentages.",
)


LISTED_NOTES = (
    "This file holds student names. Keep it, and do not share it: it is the only link from code to student.",
    "Total columns are only a check. A total that differs from the marks beside it turns red.",
)
FIELDS = {"student_id": "number", "name": "name"}  # heading: field of Listed
WRONG = PatternFill("solid", bgColor="F8C9C4")


def _status_rule(column: str) -> DataValidation:
    rule = DataValidation(type="list", formula1=f'"{",".join(STATUSES)}"', allow_blank=True)
    rule.error = f"Use one of: {', '.join(STATUSES)}."
    rule.add(f"{column}2:{column}{LAST_ROW}")
    return rule


def _score_rule(col: str, top: str, choice: bool) -> DataValidation:
    cell = f"{col}2"
    also = f'{cell}="{NOT_CHOSEN}",' if choice else ""
    rule = DataValidation(
        type="custom",
        formula1=f'OR({cell}="{ABSENT}",{cell}="{EXCUSED}",{also}'
        f"AND(ISNUMBER({cell}),{cell}>=0,{cell}<={top}))",
        allow_blank=True,
    )
    rule.promptTitle = rule.errorTitle = "Score"  # Excel allows 32 characters here
    rule.prompt = rule.error = f"A number from 0 to {top}, or {ABSENT}, or {EXCUSED}{f", or {NOT_CHOSEN}" * choice}."
    rule.add(f"{cell}:{col}{LAST_ROW}")
    return rule


def _total_rule(col: str, marks: list[str]) -> FormulaRule:
    """Red when every mark is typed, none is excused, and they do not add up to the total."""
    typed = ",".join(f'{m}2<>"",{m}2<>"{EXCUSED}"' for m in marks)
    added = "+".join(f"N({m}2)" for m in marks)
    return FormulaRule(formula=[f"AND(ISNUMBER({col}2),{typed},ABS({added}-{col}2)>0.000001)"], fill=WRONG)


def write_template(path: Path, course: Course, students: list[Listed] = ()) -> None:
    """An empty sheet, or one row per listed student with totals to check against."""
    who = [h for h in ("student_id", "name") if any(getattr(s, FIELDS[h]) for s in students)]
    heads = ["student_key", *who, "status"]
    if students:
        for a in course.assessments:
            heads += [*(i.id for i in course.items if i.assessment == a.id), total_heading(a)]
    else:
        heads += [i.id for i in course.items]
    at = {h: letter(n) for n, h in enumerate(heads, 1)}

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for col, text in enumerate(heads, 1):
        put(ws, 1, col, text, head=True)
        ws.column_dimensions[letter(col)].width = 30 if text == "name" else 14
    ws.freeze_panes = f"{letter(len(who) + 3)}2"
    ws.add_data_validation(_status_rule(at["status"]))
    chosen = {a.id: a for a in course.assessments if a.counts}
    for item in course.items:
        ws.add_data_validation(_score_rule(at[item.id], plain(item.max), item.assessment in chosen))
    for row, s in enumerate(students, 2):
        put(ws, row, 1, s.key)
        for h in who:
            put(ws, row, heads.index(h) + 1, getattr(s, FIELDS[h]))
        if s.status:
            put(ws, row, heads.index("status") + 1, s.status)
        for item, mark in s.marks.items():
            put(ws, row, heads.index(item) + 1, mark)
        for a in course.assessments:
            put(ws, row, heads.index(total_heading(a)) + 1, s.totals.get(a.id))
    if students:
        for a in course.assessments:
            col = at[total_heading(a)]
            marks = [at[i.id] for i in course.items if i.assessment == a.id]
            ws.conditional_formatting.add(f"{col}2:{col}{len(students) + 1}", _total_rule(col, marks))

    guide = wb.create_sheet("Guide")
    put(guide, 1, 1, f"{course.code} {course.title}").font = Font(bold=True, size=14)
    notes = (*NOTES, *LISTED_NOTES) if students else NOTES
    notes += tuple(
        f'{a.name}: {plain(a.counts)} of {plain(sum(i.max for i in course.items if i.assessment == a.id))} marks count. '
        f'Leave a question that the student did not choose empty, or write "{NOT_CHOSEN}". A question that was due and not answered gets 0.'
        for a in chosen.values()
    )
    for row, text in enumerate(notes, 2):
        put(guide, row, 1, text)
    head = len(notes) + 3
    for col, text in enumerate(("Item", "Assessment", "Max score", "CLO", "CLO text"), 1):
        put(guide, head, col, text, head=True)
    names = {a.id: a.name for a in course.assessments}
    texts = {c.code: c.text for c in course.clos}
    for row, i in enumerate(course.items, head + 1):
        for col, value in enumerate((i.id, names[i.assessment], i.max, i.clo, texts[i.clo]), 1):
            put(guide, row, col, value).alignment = Alignment(horizontal="left")
    for col, width in zip("ABCDE", (18, 22, 11, 8, 70), strict=True):
        guide.column_dimensions[col].width = width

    fit_page(ws)
    fit_page(guide)
    save_new(path, wb.save)  # refuses an existing file: it may hold real grades
