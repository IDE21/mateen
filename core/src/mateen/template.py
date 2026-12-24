"""Write an empty grade workbook whose headings match a course file."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.datavalidation import DataValidation

from .inputs import SHEET
from .matrix import fit_page, put
from .model import ABSENT, EXCUSED, STATUSES, Course

LAST_ROW = 1000  # typing checks reach this row; mateen build itself has no limit
NOTES = (
    "One row per student in the Grades sheet. Keep the headings in row 1 as they are.",
    "student_key: a random code, not a name or university ID. The matrix shows it.",
    f"status: {', '.join(STATUSES)}. Blank means active.",
    f'Scores: a plain number, "{ABSENT}" (counts as 0) or "{EXCUSED}" (left out for that student).',
    "A blank score for an active student is an error. Do not type formulas or percentages.",
)


def write_template(path: Path, course: Course) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for col, text in enumerate(("student_key", "status", *(i.id for i in course.items)), 1):
        put(ws, 1, col, text, head=True)
        ws.column_dimensions[letter(col)].width = 14
    ws.freeze_panes = "C2"

    status = DataValidation(type="list", formula1=f'"{",".join(STATUSES)}"', allow_blank=True)
    status.error = f"Use one of: {', '.join(STATUSES)}."
    status.add(f"B2:B{LAST_ROW}")
    ws.add_data_validation(status)
    for n, item in enumerate(course.items, 3):
        col, top = letter(n), f"{float(item.max):.15g}"
        cell = f"{col}2"
        rule = DataValidation(
            type="custom",
            formula1=f'OR({cell}="{ABSENT}",{cell}="{EXCUSED}",'
            f"AND(ISNUMBER({cell}),{cell}>=0,{cell}<={top}))",
            allow_blank=True,
        )
        rule.promptTitle = rule.errorTitle = "Score"  # Excel allows 32 characters here
        rule.prompt = rule.error = f"A number from 0 to {top}, or {ABSENT}, or {EXCUSED}."
        rule.add(f"{cell}:{col}{LAST_ROW}")
        ws.add_data_validation(rule)

    guide = wb.create_sheet("Guide")
    put(guide, 1, 1, f"{course.code} {course.title}").font = Font(bold=True, size=14)
    for row, text in enumerate(NOTES, 2):
        put(guide, row, 1, text)
    head = len(NOTES) + 3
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as f:  # "x" refuses an existing file: it may hold real grades
        wb.save(f)
