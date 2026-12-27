"""Write an empty grade workbook whose headings match a course file."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.datavalidation import DataValidation

from .files import save_new
from .inputs import arabic_total, plain, total_heading
from .matrix import fit_page, put
from .model import ABSENT, EXCUSED, NOT_CHOSEN, STATUSES, Course
from .roster import Listed
from .words import AR_AWAY, AR_STATUSES, GUIDES, HEADS, SHEETS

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
AR_NOTES = (
    "لكل طالب صف في ورقة «درجات متين». خلّ عناوين السطر الأول مثل ما هي.",
    "رمز الطالب: رمز عشوائي، مو اسم ولا رقم جامعي، لأنه يظهر في المصفوفة.",
    f"الحالة: {'، '.join(AR_STATUSES.values())}. والفاضي يعني نشط.",
    f"الدرجات: رقم عادي، أو «{AR_AWAY[ABSENT]}» وينحسب صفر، أو «{AR_AWAY[EXCUSED]}» وما ينحسب السؤال على الطالب.",
    "الخانة الفاضية لطالب نشط خطأ يوقف العمل. لا تكتب معادلات ولا نسب مئوية.",
)
AR_LISTED_NOTES = (
    "هذا الملف فيه أسماء الطلاب. احتفظ به ولا تشاركه: هو الوحيد اللي يربط الرمز بالطالب.",
    "أعمدة المجموع للفحص فقط. إذا ما طابق المجموع درجات الأسئلة اللي جنبه، يصير أحمر.",
)
FIELDS = {"student_id": "number", "name": "name"}  # heading: field of Listed
WRONG = PatternFill("solid", bgColor="F8C9C4")


def _status_rule(column: str, arabic: bool) -> DataValidation:
    words = AR_STATUSES.values() if arabic else STATUSES
    rule = DataValidation(type="list", formula1=f'"{",".join(words)}"', allow_blank=True)
    rule.error = f"اختر وحدة من: {'، '.join(words)}." if arabic else f"Use one of: {', '.join(words)}."
    rule.add(f"{column}2:{column}{LAST_ROW}")
    return rule


def _score_rule(col: str, top: str, choice: bool, arabic: bool) -> DataValidation:
    cell = f"{col}2"
    words = [ABSENT, EXCUSED, "غائب", "غائبة", "معذور", "معذورة", *([NOT_CHOSEN, "لم يختر"] if choice else [])]  # both languages are read
    known = ",".join(f'{cell}="{w}"' for w in words)
    rule = DataValidation(
        type="custom",
        formula1=f"OR({known},"
        f"AND(ISNUMBER({cell}),{cell}>=0,{cell}<={top}))",
        allow_blank=True,
    )
    rule.promptTitle = rule.errorTitle = "Score"  # Excel allows 32 characters here
    rule.prompt = rule.error = f"A number from 0 to {top}, or {ABSENT}, or {EXCUSED}{f", or {NOT_CHOSEN}" * choice}."
    if arabic:
        rule.promptTitle = rule.errorTitle = "الدرجة"
        rule.prompt = rule.error = f"رقم من 0 إلى {top}، أو {AR_AWAY[ABSENT]}، أو {AR_AWAY[EXCUSED]}{f'، أو {AR_AWAY[NOT_CHOSEN]}' * choice}."
    rule.add(f"{cell}:{col}{LAST_ROW}")
    return rule


def _total_rule(col: str, marks: list[str]) -> FormulaRule:
    """Red when every mark is typed, none is excused, and they do not add up to the total."""
    typed = ",".join(f'{m}2<>"",{m}2<>"{EXCUSED}",LEFT({m}2,5)<>"{AR_AWAY[EXCUSED]}"' for m in marks)
    added = "+".join(f"N({m}2)" for m in marks)
    return FormulaRule(formula=[f"AND(ISNUMBER({col}2),{typed},ABS({added}-{col}2)>0.000001)"], fill=WRONG)


def write_template(path: Path, course: Course, students: list[Listed] = (), arabic: bool = False) -> None:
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
    ws.title = SHEETS[arabic]
    shown = HEADS | {total_heading(a): arabic_total(a) for a in course.assessments} if arabic else {}
    for col, text in enumerate(heads, 1):
        put(ws, 1, col, shown.get(text, text), head=True)
        ws.column_dimensions[letter(col)].width = 30 if text == "name" else 14
    ws.freeze_panes = f"{letter(len(who) + 3)}2"
    ws.add_data_validation(_status_rule(at["status"], arabic))
    chosen = {a.id: a for a in course.assessments if a.counts}
    for item in course.items:
        ws.add_data_validation(_score_rule(at[item.id], plain(item.max), item.assessment in chosen, arabic))
    for row, s in enumerate(students, 2):
        put(ws, row, 1, s.key)
        for h in who:
            put(ws, row, heads.index(h) + 1, getattr(s, FIELDS[h]))
        if s.status:
            put(ws, row, heads.index("status") + 1, AR_STATUSES[s.status] if arabic else s.status)
        for item, mark in s.marks.items():
            put(ws, row, heads.index(item) + 1, AR_AWAY.get(mark, mark) if arabic else mark)
        for a in course.assessments:
            put(ws, row, heads.index(total_heading(a)) + 1, s.totals.get(a.id))
    if students:
        for a in course.assessments:
            col = at[total_heading(a)]
            marks = [at[i.id] for i in course.items if i.assessment == a.id]
            ws.conditional_formatting.add(f"{col}2:{col}{len(students) + 1}", _total_rule(col, marks))

    guide = wb.create_sheet(GUIDES[arabic])
    put(guide, 1, 1, f"{course.code} {course.title}").font = Font(bold=True, size=14)
    own, listed = (AR_NOTES, AR_LISTED_NOTES) if arabic else (NOTES, LISTED_NOTES)
    notes = (*own, *listed) if students else own
    notes += tuple(
        f"{a.name}: ينحسب {plain(a.counts)} من {plain(sum(i.max for i in course.items if i.assessment == a.id))}. خلّ السؤال اللي ما اختاره الطالب فاضي، أو اكتب «{AR_AWAY[NOT_CHOSEN]}». والسؤال اللي كان عليه وما جاوبه درجته 0."
        if arabic else
        f'{a.name}: {plain(a.counts)} of {plain(sum(i.max for i in course.items if i.assessment == a.id))} marks count. '
        f'Leave a question that the student did not choose empty, or write "{NOT_CHOSEN}". A question that was due and not answered gets 0.'
        for a in chosen.values()
    )
    for row, text in enumerate(notes, 2):
        put(guide, row, 1, text)
    head = len(notes) + 3
    for col, text in enumerate(("البند", "التقييم", "الدرجة", "رمز المخرج", "المخرج") if arabic else ("Item", "Assessment", "Max score", "CLO", "CLO text"), 1):
        put(guide, head, col, text, head=True)
    names = {a.id: a.name for a in course.assessments}
    texts = {c.code: c.text for c in course.clos}
    for row, i in enumerate(course.items, head + 1):
        for col, value in enumerate((i.id, names[i.assessment], i.max, i.clo, texts[i.clo]), 1):
            put(guide, row, col, value).alignment = Alignment(horizontal="left")
    for col, width in zip("ABCDE", (18, 22, 11, 8, 70), strict=True):
        guide.column_dimensions[col].width = width

    if arabic:
        ws.sheet_view.rightToLeft = guide.sheet_view.rightToLeft = True
        for cell in (c for r in guide.iter_rows() for c in r if c.value is not None and c.row != head):
            cell.alignment = Alignment(horizontal="right", readingOrder=2)  # else a full stop lands on the wrong side
    fit_page(ws)
    fit_page(guide)
    save_new(path, wb.save)  # refuses an existing file: it may hold real grades
