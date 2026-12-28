"""Write the CLO matrix workbook. Every derived number is a live formula."""

from fractions import Fraction
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as letter

from .assessment import Results
from .model import NOT_CHOSEN, Course, Student
from .report import BANNER

HEAD = PatternFill("solid", fgColor="0B7D72")
SOFT = PatternFill("solid", fgColor="EAF5F3")
FIRST = 4  # first student row in Points and Achievement
MAP_HEAD = 4  # header row of the item table in Mapping


def put(ws, row: int, col: int, value, *, formula=False, head=False, fmt=None, side=None):
    """Write one cell. Text stays text even when it starts with "="."""
    if isinstance(value, Fraction):
        value = value.numerator if value.denominator == 1 else float(value)
    cell = ws.cell(row, col, value)
    if isinstance(value, str) and not formula:
        cell.data_type = "s"
    if head:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HEAD
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if side:
        cell.alignment = Alignment(horizontal=side)
    if fmt:
        cell.number_format = fmt
    return cell


def fit_page(ws) -> None:
    """Print landscape, one page wide, as many pages long as needed."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def write_matrix(path: Path, course: Course, students: list[Student], results: Results) -> None:
    wb = Workbook()
    mapping = wb.active
    mapping.title = "Mapping"
    scores, points, achievement = (wb.create_sheet(n) for n in ("Scores", "Points", "Achievement"))
    active = [(row, s) for row, s in enumerate(students, 2) if s.status == "active"]
    _mapping(mapping, course, students)
    _scores(scores, course, students)
    _points(points, course, active)
    _achievement(achievement, course, results, active)
    sheets = [(mapping, "A5"), (scores, "C2"), (points, "C4"), (achievement, "B4")]
    if len(names := list(dict.fromkeys(s.section for s in students))) > 1:
        sheets.append((wb.create_sheet("Sections"), "B2"))
        _sections(sheets[-1][0], results, names, [s for _, s in active])
    for ws, freeze in sheets:
        ws.freeze_panes = freeze
        ws.oddHeader.center.text = BANNER  # on every printed page
        fit_page(ws)
    wb.save(path)


def _mapping(ws, course: Course, students: list[Student]) -> None:
    put(ws, 1, 1, course.title, side="left").font = Font(bold=True, size=14)
    put(ws, 2, 1, f"{course.code} | Section{'s' * (len({s.section for s in students}) > 1)} {course.section} | {course.semester} {course.academic_year}", side="left")
    put(ws, 3, 1, BANNER, side="left").font = Font(bold=True, color="B02020")
    heads = ("Item", "Assessment", "Assessment weight", "Max score", "Item weight", "CLO", "PLO", "CLO text")
    for col, text in enumerate(heads, 1):
        put(ws, MAP_HEAD, col, text, head=True)
    weights = {a.id: a.weight for a in course.assessments}
    clos = {c.code: c for c in course.clos}
    first, last = MAP_HEAD + 1, MAP_HEAD + len(course.items)
    for row, item in enumerate(course.items, first):
        same = f"--($B${first}:$B${last}=B{row}),$D${first}:$D${last}"
        put(ws, row, 1, item.id)
        put(ws, row, 2, item.assessment)
        put(ws, row, 3, weights[item.assessment])
        put(ws, row, 4, item.max)
        put(ws, row, 5, f"=C{row}*D{row}/SUMPRODUCT({same})", formula=True, fmt="0.00")
        put(ws, row, 6, item.clo, side="center")
        put(ws, row, 7, clos[item.clo].plo, side="center")
        put(ws, row, 8, clos[item.clo].text)
    for col, width in zip("ABCDEFGH", (16, 16, 13, 11, 12, 8, 8, 70), strict=True):
        ws.column_dimensions[col].width = width


def _scores(ws, course: Course, students: list[Student]) -> None:
    for col, text in enumerate(("student_key", "status", *(i.id for i in course.items)), 1):
        put(ws, 1, col, text, head=True)
        ws.column_dimensions[letter(col)].width = 14
    for row, s in enumerate(students, 2):
        put(ws, row, 1, s.key)
        put(ws, row, 2, s.status)
        for col, item in enumerate(course.items, 3):
            if item.id in s.scores:
                put(ws, row, col, s.scores[item.id])


def _points(ws, course: Course, active: list[tuple[int, Student]]) -> None:
    for row, text in enumerate(("Item", "CLO", "Item weight"), 1):
        put(ws, row, 1, text, head=True)
        put(ws, row, 2, "Scores row" if row == 3 else None, head=True)
    ws.column_dimensions["A"].width = ws.column_dimensions["B"].width = 14
    choice, gap = any(a.counts for a in course.assessments), len(course.items) + 4
    for n, item in enumerate(course.items):
        col, source = letter(n + 3), MAP_HEAD + 1 + n
        if choice:
            put(ws, 1, n + gap, f"{item.id}: weight for this student", head=True)
            put(ws, 2, n + gap, item.clo, head=True)
            ws.column_dimensions[letter(n + gap)].width = 13
        put(ws, 1, n + 3, item.id, head=True)
        put(ws, 2, n + 3, item.clo, head=True)
        put(ws, 3, n + 3, f"=Mapping!$E${source}", formula=True, head=True, fmt="0.00")
        ws.column_dimensions[col].width = 13
        for row, (src, _) in enumerate(active, FIRST):
            cell = f"Scores!{col}{src}"
            if choice:  # what the item is worth to this student stands in a second block
                worth = f"{letter(n + gap)}{row}"
                put(ws, row, n + 3, f'=IF({worth}="","",IF({cell}="absent",0,{cell}/Mapping!$D${source}*{worth}))', formula=True, fmt="0.00")
                put(ws, row, n + gap, _worth(course, n, src, f"{col}$3"), formula=True, fmt="0.00")
                continue
            put(
                ws, row, n + 3,
                f'=IF({cell}="excused","",IF({cell}="absent",0,{cell}/Mapping!$D${source}*{col}$3))',
                formula=True, fmt="0.00",
            )  # fmt: skip
    for row, (src, s) in enumerate(active, FIRST):
        put(ws, row, 1, s.key)
        put(ws, row, 2, src)


def _worth(course: Course, n: int, src: int, weight: str) -> str:
    """The course marks of item n for one student: the questions chosen share the weight of their paper."""
    item, cell = course.items[n], lambda k: f"Scores!{letter(k + 3)}{src}"
    if next(a.counts for a in course.assessments if a.id == item.assessment):
        due = "+".join(f'({cell(k)}<>"{NOT_CHOSEN}")*Mapping!$D${MAP_HEAD + 1 + k}' for k, i in enumerate(course.items) if i.assessment == item.assessment)
        weight = f"Mapping!$C${MAP_HEAD + 1 + n}*Mapping!$D${MAP_HEAD + 1 + n}/({due})"
    return f'=IF(OR({cell(n)}="excused",{cell(n)}="{NOT_CHOSEN}"),"",{weight})'


def _achievement(ws, course: Course, results: Results, active: list[tuple[int, Student]]) -> None:
    put(ws, 1, 1, "Mastery threshold").font = Font(bold=True)
    put(ws, 1, 2, course.threshold, fmt="0.0%")
    put(ws, 1, 3, f"Source: {course.threshold_source}")
    put(ws, 2, 1, "CLO", head=True)
    put(ws, 3, 1, "student_key", head=True)
    ws.column_dimensions["A"].width = 20
    end = letter(len(course.items) + 2)
    codes, weights = f"Points!$C$2:${end}$2", f"Points!$C$3:${end}$3"
    choice, gap = any(a.counts for a in course.assessments), len(course.items) + 4
    last = max(FIRST, FIRST + len(active) - 1)
    foot = last + 2
    for row, (_, s) in enumerate(active, FIRST):
        put(ws, row, 1, s.key)
    labels = ("Target", "Students achieved", "Students counted", "Actual level", "Target met")
    for row, text in enumerate(labels, foot):
        put(ws, row, 1, text).font = Font(bold=True)

    for n, result in enumerate(results.clos):
        c = 2 + 3 * n
        earned, available, achieved = letter(c), letter(c + 1), letter(c + 2)
        for offset, text in enumerate(("Earned", "Available", "Achieved")):
            put(ws, 2, c + offset, result.clo.code, head=True)
            put(ws, 3, c + offset, text, head=True)
            ws.column_dimensions[letter(c + offset)].width = 11
        for row in range(FIRST, FIRST + len(active)):
            marks = f"Points!$C{row}:${end}{row}"
            formulas = (
                f"=SUMPRODUCT(--({codes}={earned}$2),{marks})",
                f"=SUMPRODUCT(--({codes}={available}$2),Points!${letter(gap)}{row}:${letter(gap + len(course.items) - 1)}{row})"
                if choice else f'=SUMPRODUCT(({codes}={available}$2)*({marks}<>""),{weights})',
                f'=IF({available}{row}=0,"",IF({earned}{row}>=$B$1*{available}{row}-0.000000001,1,0))',
            )
            for offset, f in enumerate(formulas):
                put(ws, row, c + offset, f, formula=True, fmt="0" if offset == 2 else "0.00")
        span = f"{achieved}{FIRST}:{achieved}{last}"
        target = result.clo.target
        put(ws, foot, c + 2, "Not provided" if target is None else target, fmt="0.0%")
        put(ws, foot + 1, c + 2, f"=SUM({span})", formula=True)
        put(ws, foot + 2, c + 2, f"=COUNT({span})", formula=True)
        put(ws, foot + 3, c + 2, f'=IF(COUNT({span})=0,"N/A",SUM({span})/COUNT({span}))',
             formula=True, fmt="0.0%")  # fmt: skip
        goal, actual = f"{achieved}{foot}", f"{achieved}{foot + 3}"
        put(ws, foot + 4, c + 2,
             f'=IF(COUNT({goal},{actual})<2,"N/A",IF({actual}>={goal}-0.000000001,"Yes","No"))',
             formula=True).alignment = Alignment(horizontal="right")  # fmt: skip
        for row in range(foot, foot + 5):
            ws.cell(row, c + 2).fill = SOFT


def _sections(ws, results: Results, names: list[str], active: list[Student]) -> None:
    """The actual level of each outcome in each section. The students stand section by section, so each section is one range."""
    for col, text in enumerate(("Section", "Students counted", *(r.clo.code for r in results.clos)), 1):
        put(ws, 1, col, text, head=True)
        ws.column_dimensions[letter(col)].width = 18 if col < 3 else 11
    rows = [(name, [n for n, s in enumerate(active, FIRST) if s.section == name]) for name in names]
    rows.append(("All sections", list(range(FIRST, FIRST + len(active)))))
    for row, (name, at) in enumerate(rows, 2):
        put(ws, row, 1, name).font = Font(bold=True)
        put(ws, row, 2, len(at))
        for n in range(len(results.clos)):
            col = letter(4 + 3 * n)  # Achieved, in the sheet Achievement
            span = f"Achievement!{col}{at[0]}:{col}{at[-1]}" if at else ""
            put(ws, row, 3 + n, f'=IF(COUNT({span})=0,"N/A",SUM({span})/COUNT({span}))' if at else "N/A", formula=bool(at), fmt="0.0%")
    target = len(rows) + 2
    put(ws, target, 1, "Target").font = Font(bold=True)
    for n, r in enumerate(results.clos):
        put(ws, target, 3 + n, "Not provided" if r.clo.target is None else r.clo.target, fmt="0.0%")
