"""The workbook where the instructor checks what Mateen read. Once checked, it is the course file."""

import datetime
import re
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .files import TooLarge, open_book, save_new
from .intake import CHOICE, LATIN, Question, Specification, _clean, key_words, measured_by
from .matrix import fit_page, put
from .model import DOMAINS, InputError

LAST = 300  # rows covered by the lists and colours
ORANGE = PatternFill("solid", bgColor="FCE4B6")
RED = PatternFill("solid", bgColor="F8C9C4")
IDENTITY = {
    "title": "Course title", "code": "Course code", "program": "Program", "department": "Department",
    "college": "College", "institution": "Institution", "academic_year": "Academic year, such as 2026-2027",
    "semester": "Semester", "instructor": "Your name", "coordinator": "Course coordinator", "section": "Section number",
}  # fmt: skip
POLICY = {
    "mastery_threshold": "Share of an outcome's marks a student needs to achieve it, such as 80%. Your college decides it",
    "source": "Where that rule is written",
}
REPORT = {
    "location": "Optional. Main campus or branch", "sections": "Optional. Number of sections",
    "date": "Optional. Report date, such as 2026-12-24. Empty means the day the report is made",
    "first_offering": 'Optional. Type "yes" if the course was never taught before',
    "student_evaluation": "Optional. What students said about the course",
}  # fmt: skip
CHECKED = "checked"
CHECKED_TEXT = 'Type "yes" after you compared the outcomes and weights with your specification'
COLUMNS = {
    "Course": (("Field", 20), ("What it is", 60), ("Value", 45), ("Read from", 34)),
    "Outcomes": (("Code", 8), ("Domain", 13), ("Outcome", 70), ("PLO", 9), ("Target", 9), ("Read from", 34),
                 ("Measured by", 34)),
    "Assessments": (("Assessment", 28), ("Weight", 9), ("Questions", 11), ("Total marks", 12), ("Read from", 34),
                    ("Marks that count", 17)),
    "Questions": (("Item", 18), ("Assessment", 18), ("Marks", 8), ("Question", 60), ("Outcome", 10), ("Outcome text", 40),
                  ("Look at this", 34), ("Checked", 10), ("Read from", 30)),
    "Topics": (("Topic", 50), ("Covered", 10), ("Reason", 40), ("Impact on outcomes", 40), ("Compensating action", 40), ("Read from", 34)),
    "Last offering": (("Action", 50), ("Achieved", 11), ("Comments", 50)),
}  # fmt: skip
TOPICS = "Topics"  # not in a course file that Mateen made before 0.4
LAST_RESULTS = "Last results"  # only there once the report of the last offering was read
LAST_HEADS = (("Code", 8), ("Outcome", 70), ("Target", 9), ("Actual", 9), ("Threshold", 11))
NOTES = (
    "Mateen is an assistant and makes mistakes. Compare every sheet with your own files before you type yes.",
    "Red cells are missing. Mateen leaves a cell empty when it is not sure; it does not guess.",
    "Orange outcome: the specification measures that outcome by other assessments, not by this one. Check the choice, or the paper.",
    "Outcomes: type the target of each outcome, such as 75%. Your course coordinator sets it. The specification does not have it.",
    "Assessments: compare the number of questions and the total marks with your papers. The weights must add up to 100.",
    "Marks that count: only for a paper that lets the student choose, such as 40 when four questions of five are answered. Otherwise leave it empty.",
    "Questions: read each question beside its outcome, correct the outcome if needed, then type yes.",
    "If a question measures two outcomes, add a row for each part, each with its own item name, marks and outcome.",
    "An assessment with no question file has one row. Split it if it measures more than one outcome.",
    "Topics: optional. Type yes or no beside each topic, and why it was not covered. The report names only those that were not.",
    "Last offering: the improvements promised last time and how much of each was done. Leave it empty if there were none.",
    "Next: mateen template THIS-FILE --out grades.xlsx, fill in the marks, then mateen build THIS-FILE grades.xlsx --out out.",
)

PAPER = "Mateen exam, question"  # with its number: where a row of the course file came from
WHOLE = "No question file: "  # an assessment that is one line
PROPOSED = "Outcomes proposed by:"
UNCLEAR = "Unclear: "  # before the words of the specification that name no assessment for sure


def short_name(name: str) -> str:
    return "_".join(key_words(name, LATIN) or re.findall(r"\w+", name.lower()))


def _items(spec: Specification, questions: list[Question]) -> list[Question]:
    """Questions in the order of the assessments, and one line for each assessment that has none."""
    names = [a.name for a in spec.assessments]
    out = [q for q in questions if q.assessment not in names]
    for a in spec.assessments:
        mine = [q for q in questions if q.assessment == a.name]
        whole = f"{WHOLE}the whole assessment is one line. Split it if it measures more than one outcome."
        out += mine or [Question(short_name(a.name), a.name, a.weight, a.name, a.source, note=whole)]
    return out


def _item_names(items: list[Question]) -> list[str]:
    """Q1 becomes midterm_q1; a name of the instructor's own is kept; a repeated one gets a number."""
    out, used = [], Counter()
    for q in items:
        name = f"{short_name(q.assessment) or 'item'}_{q.label.lower()}" if re.fullmatch(r"Q\d+\w?", q.label) else q.label
        used[name.casefold()] += 1
        n = used[name.casefold()]
        out.append(name if n == 1 else f"{name}_{n}")
    return out


def _sheet(wb: Workbook, name: str, rows: list[tuple], texts: tuple[str, ...] = ()):
    ws = wb.create_sheet(name)
    for col, (head, width) in enumerate(COLUMNS[name], 1):
        ws.column_dimensions[put(ws, 1, col, head, head=True).column_letter].width = width
    for n, row in enumerate(rows, 2):
        for col, value in enumerate(row, 1):
            cell = put(ws, n, col, value or None if isinstance(value, str) else value)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for col, formula in formulas(name, n).items():
            put(ws, n, col, formula, formula=True)
    for letter in texts:  # stops Excel from turning the code 1.10 into the number 1.1
        for n in range(2, LAST + 1):
            ws[f"{letter}{n}"].number_format = "@"
    ws.freeze_panes = "B2"
    fit_page(ws)
    return ws


def formulas(sheet: str, n: int) -> dict[int, str]:
    """The calculated cells of row n, by column."""
    if sheet == "Assessments":
        return {3: f"=COUNTIF(Questions!$B$2:$B${LAST},A{n})",
                4: f"=SUMIF(Questions!$B$2:$B${LAST},A{n},Questions!$C$2:$C${LAST})"}  # fmt: skip
    if sheet == "Questions":
        found = f"INDEX(Outcomes!$C$2:$C${LAST},MATCH(E{n},Outcomes!$A$2:$A${LAST},0))"
        return {6: f'=IF(E{n}="","",IFERROR({found},"Not in the Outcomes sheet"))'}
    return {}


def _choices(ws, column: str, formula: str, message: str) -> None:
    rule = DataValidation(type="list", formula1=formula, allow_blank=True)
    rule.error = message
    rule.add(f"{column}2:{column}{LAST}")
    ws.add_data_validation(rule)


def _red(ws, area: str, formula: str) -> None:
    ws.conditional_formatting.add(area, FormulaRule(formula=[formula], fill=RED))


def topics_sheet(wb: Workbook, topics: list = ()):
    ws = _sheet(wb, TOPICS, [(t.text, None, None, None, None, t.source) for t in topics])
    _choices(ws, "B", '"yes,no"', "Type yes, or no.")
    return ws


def write_check(path: Path, spec: Specification, questions: list[Question], model: str | None) -> list[Question]:
    """Write the workbook. Returns its question lines, so the caller can say what needs attention."""
    items = _items(spec, questions)
    if model is None:
        items = [q if q.outcome or q.note else Question(**{**vars(q), "note": "Choose the outcome."}) for q in items]
    wb = Workbook()
    wb.remove(wb.active)

    read = {f: (v.value, v.source) for f, v in spec.course.items()}
    fields = {**IDENTITY, **POLICY, **REPORT, CHECKED: CHECKED_TEXT}
    ws = _sheet(wb, "Course", [(f, text, *read.get(f, (None, None))) for f, text in fields.items()])
    ws.freeze_panes = "C2"
    rows = {f: n for n, f in enumerate(fields, 2)}
    ws[f"C{rows['mastery_threshold']}"].number_format = "0%"
    ws[f"C{rows['section']}"].number_format = "@"
    needed = [n for f, n in rows.items() if f not in REPORT]
    for n in needed:
        _red(ws, f"C{n}", f'TRIM(C{n})=""')

    names = [a.name for a in spec.assessments]
    measured = ["; ".join(n for n in names if n in by) if (by := measured_by(c.methods, names)) else UNCLEAR + _clean(c.methods) if c.methods.strip() else ""
                for c in spec.clos]  # fmt: skip
    ws = _sheet(wb, "Outcomes", [(c.code, c.domain, c.text, c.plo, None, c.source, by)
                                 for c, by in zip(spec.clos, measured, strict=True)], ("A",))  # fmt: skip
    for n in range(2, LAST + 1):
        ws[f"E{n}"].number_format = "0%"
    _choices(ws, "B", f'"{",".join(DOMAINS)}"', f"Use one of: {', '.join(DOMAINS)}.")
    _red(ws, f"A2:E{LAST}", 'AND($C2<>"",A2="")')

    ws = _sheet(wb, "Assessments", [(a.name, a.weight, None, None, a.source, None) for a in spec.assessments])
    _red(ws, f"B2:B{LAST}", 'AND($A2<>"",B2="")')
    _red(ws, f"F2:F{LAST}", f'AND($A2<>"",F2="",COUNTIFS(Questions!$B$2:$B${LAST},$A2,Questions!$G$2:$G${LAST},"*{CHOICE[:37]}*")>0)')

    ws = _sheet(
        wb, "Questions",
        [(name, q.assessment, q.marks, q.text, q.outcome, None, q.note, None, q.source)
         for name, q in zip(_item_names(items), items, strict=True)],
        ("E",),
    )  # fmt: skip
    _choices(ws, "B", f"Assessments!$A$2:$A${LAST}", "Use a name from the Assessments sheet.")
    _choices(ws, "E", f"Outcomes!$A$2:$A${LAST}", "Use a code from the Outcomes sheet.")
    _choices(ws, "H", '"yes"', "Type yes after you checked this question.")
    for column in "BCEH":
        _red(ws, f"{column}2:{column}{LAST}", f'AND($A2<>"",{column}2="")')
    by = f"INDEX(Outcomes!$G$2:$G${LAST},MATCH($E2,Outcomes!$A$2:$A${LAST},0))"
    elsewhere = f'IFERROR(AND($B2<>"",{by}<>"",LEFT({by},{len(UNCLEAR)})<>"{UNCLEAR}",ISERROR(FIND("; "&$B2&"; ","; "&{by}&"; "))),FALSE)'
    ws.conditional_formatting.add(f"E2:E{LAST}", FormulaRule(formula=[elsewhere], fill=ORANGE))

    topics_sheet(wb, spec.topics)
    ws = _sheet(wb, "Last offering", [])
    for n in range(2, 51):
        ws[f"B{n}"].number_format = "0%"

    guide = wb.create_sheet("Guide")
    put(guide, 1, 1, "How to check this file").font = Font(bold=True, size=14)
    for n, note in enumerate((*NOTES, f"{PROPOSED} {model or 'nobody. Choose each one yourself'}."), 2):
        put(guide, n, 1, note).alignment = Alignment(wrap_text=True)
    guide.column_dimensions["A"].width = 120
    fit_page(guide)
    save_new(path, wb.save)  # refuses an existing file: it may hold the instructor's corrections
    return items


def open_check(path: Path) -> Workbook:
    path = Path(path)
    try:
        wb = open_book(path)
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as an .xlsx workbook."]) from None
    for name, columns in COLUMNS.items():
        if name == TOPICS and name not in wb.sheetnames:
            continue
        heads = [h for h, _ in columns]
        found = [c.value for c in wb[name][1][: len(heads)]] if name in wb.sheetnames else []
        if found != heads and not (name in ("Outcomes", "Assessments") and [h for h in found if h] == heads[:-1]):  # made before that column
            raise InputError([f"{path.name}: this is not a course file made by mateen read (sheet {name})."])
    return wb


def read_check(path: Path) -> dict:
    """The checked workbook as the same tables a course.toml has. Every problem names its cell."""
    path = Path(path)
    wb = open_check(path)
    problems: list[str] = []

    def problem(cell, message: str) -> None:
        problems.append(f"{path.name} {cell.parent.title}!{cell.coordinate}: {message}")

    def raw(cell):
        if cell.data_type == "f":
            problem(cell, "contains a formula. Type the value instead.")
            return None
        value = cell.value.strip() if isinstance(cell.value, str) else cell.value
        return None if value == "" else value

    def text(cell, what: str, needed=True) -> str | None:
        value = raw(cell)
        if value is None:
            if needed and cell.data_type != "f":
                problem(cell, f"{what} is empty.")
            return None
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value)

    def number(cell, what: str, share=False, needed=True):
        """share: a part of 1, typed as 75%. Otherwise a plain number, so 25% means 25."""
        value = raw(cell)
        if value is None:
            if needed and cell.data_type != "f":
                problem(cell, f"{what} is empty.")
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            problem(cell, f"{what} must be a number.")
            return None
        if share and value > 1:
            problem(cell, f"{what} must be a percentage from 0% to 100%, such as 75%.")
            return None
        return round(value * 100, 10) if not share and "%" in cell.number_format else value

    def lines(name: str, own: int):
        """Rows with something typed in the first columns; the others hold only formulas."""
        for row in wb[name].iter_rows(min_row=2, max_col=len(COLUMNS[name])):
            if any(c.value not in (None, "") for c in row[:own]):
                yield row

    cells = {r[0].value: r[2] for r in wb["Course"].iter_rows(min_row=2, max_col=3) if r[0].value}
    absent = [f for f in (*IDENTITY, *POLICY, *REPORT, CHECKED) if f not in cells]
    if absent:
        raise InputError([f'{path.name}: the Course sheet has no line for "{f}".' for f in absent])
    data: dict = {"course": {f: text(cells[f], f'"{f}"') for f in IDENTITY}}
    data["policy"] = {
        "mastery_threshold": number(cells["mastery_threshold"], '"mastery_threshold"', share=True),
        "source": text(cells["source"], '"source"'),
    }
    report = {f: text(cells[f], f, needed=False) for f in ("location", "student_evaluation")}
    report["sections"] = number(cells["sections"], '"sections"', needed=False)
    if isinstance(report["sections"], float) and report["sections"].is_integer():
        report["sections"] = int(report["sections"])
    day = raw(cells["date"])
    if isinstance(day, str):
        try:
            day = datetime.date.fromisoformat(day)
        except ValueError:
            problem(cells["date"], '"date" must be written like 2026-12-24.')
    report["date"] = day.date() if isinstance(day, datetime.datetime) else day
    first = str(raw(cells["first_offering"]) or "no").lower()
    if first not in ("yes", "no"):
        problem(cells["first_offering"], '"first_offering" must be yes, or empty.')
    report["first_offering"] = first == "yes"
    data["report"] = {k: v for k, v in report.items() if v is not None}
    if str(raw(cells[CHECKED]) or "").lower() != "yes":
        problem(cells[CHECKED], f'"{CHECKED}": compare the outcomes and weights with your specification, then type "yes".')

    data["clos"] = []
    for code, domain, outcome, plo, target, *_ in lines("Outcomes", 5):
        clo = {"code": text(code, "the code"), "domain": text(domain, "the domain"),
               "text": text(outcome, "the outcome"), "plo": text(plo, "the PLO")}  # fmt: skip
        goal = number(target, "the target", share=True, needed=False)
        data["clos"].append(clo if goal is None else {**clo, "target": goal})
    data["assessments"], ids = [], {}
    choice = {str(r[1].value).strip() for r in lines("Questions", 5) if CHOICE in str(r[6].value or "")}
    for name, weight, _, _, _, counts in lines("Assessments", 2):
        title = text(name, "the name")
        if title in ids:
            problem(name, "this name is used twice. Give each assessment its own name.")
        elif title:
            short = short_name(title)
            same = sum(i == short or i.startswith(f"{short}_") for i in ids.values())
            ids[title] = f"{short}_{same + 1}" if short in ids.values() else short
        entry = {"id": ids.get(title), "name": title, "weight": number(weight, "the weight")}
        if title in choice and raw(counts) is None:
            problem(counts, "students may leave out some questions of this assessment. Type how many of its marks count.")
        elif (marks := number(counts, "the number of marks that count", needed=False)) is not None:
            entry["counts"] = marks
        data["assessments"].append(entry)
    codes = {c["code"] for c in data["clos"]}
    data["items"] = []
    for item, assessment, marks, _, outcome, _, _, checked, _ in lines("Questions", 5):
        name, code = text(assessment, "the assessment"), text(outcome, "the outcome")
        if name and name not in ids:
            problem(assessment, "this name is not in the Assessments sheet.")
        if code and code not in codes:
            problem(outcome, "this code is not in the Outcomes sheet.")
        if str(raw(checked) or "").lower() != "yes":
            problem(checked, 'read the question beside its outcome, then type "yes".')
        data["items"].append({"id": text(item, "the item name"), "assessment": ids.get(name),
                              "max": number(marks, "the marks"), "clo": code})  # fmt: skip
    topics = []
    for topic, covered, *said in lines(TOPICS, 5) if TOPICS in wb.sheetnames else ():
        entry, word = {"topic": text(topic, "the topic")}, str(raw(covered) or "").lower()
        if word not in ("yes", "no", ""):
            problem(covered, "type yes, no, or leave it empty.")
        elif word:
            entry["covered"] = word == "yes"
        entry |= {f: v for f, c in zip(("reason", "impact", "instead"), said, strict=False) if (v := text(c, f, needed=False)) is not None}
        topics.append(entry)
    if topics:
        data["topics"] = topics
    actions = []
    for action, done, comment in lines("Last offering", 3):
        entry = {"action": text(action, "the action"), "achieved": number(done, "the share achieved", share=True)}
        said = text(comment, "the comment", needed=False)
        actions.append(entry if said is None else {**entry, "comment": said})
    if actions:
        data["previous_actions"] = actions
    if LAST_RESULTS in wb.sheetnames:
        data["last_results"] = []
        for code, outcome, *shares in wb[LAST_RESULTS].iter_rows(min_row=2, max_col=len(LAST_HEADS)):
            if any(c.value not in (None, "") for c in (code, outcome, *shares)):
                entry = {"code": text(code, "the code"), "text": text(outcome, "the outcome")}
                known = zip(("target", "actual", "threshold"), shares, strict=True)
                entry |= {f: v for f, c in known if (v := number(c, f"the {f}", share=True, needed=False)) is not None}
                data["last_results"].append(entry)
        if not data["last_results"]:
            del data["last_results"]
    if problems:
        raise InputError(problems)
    return data
