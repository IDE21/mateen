"""Suggested wording for the report: what the model is told, and the file the instructor reviews."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

from .assessment import Results
from .matrix import fit_page, put
from .model import Course, InputError
from .report import percent

SHEET = "Drafts"
GRADES, RECOMMENDATIONS, PLAN = "Comment on Student Grades", "Recommendations", "Improvement plan"
HEADS = ("Place", "Results", "Text", "Actions", "Needed Support", "Question for you", "Decision")
WIDTHS = (18, 26, 55, 34, 28, 34, 11)
NOTES = (
    "These are suggestions from a model on your computer. It saw which outcomes met their target, no student data.",
    "Edit Text, Actions and Needed Support freely, then set Decision to accept or reject.",
    "Only accepted rows go into the report. A blank Decision counts as reject.",
    "Question for you is for your own thinking. It never goes into the report.",
    "If grades or the course file change the results, run mateen draft again.",
)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
# Mateen states the results. A model that restates them gets them wrong, so any such wording is refused.
CLAIM = re.compile(
    r"\d|\b(majority|minority|(most|many|few|some|half)( of the)? students|percent(age)?"
    r"|failed|struggled|exceeded|achieved|(under)?performed|scored)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Place:
    """One written field of the report: what Mateen states, and what the model may add."""

    name: str
    lead: str = ""
    prompt: str = ""
    schema: dict | None = None  # None: Mateen's sentence is enough


@dataclass(frozen=True)
class Row:
    place: str
    text: str
    actions: str = ""
    support: str = ""
    question: str = field(default="", compare=False)
    results: str = field(default="", compare=False)


@dataclass(frozen=True)
class Drafts:
    rows: tuple[Row, ...]
    model: str


def facts(course: Course, results: Results) -> dict:
    """The combined results behind the drafts, with no student and no name."""
    names = {a.id: a.name for a in course.assessments}
    clos = []
    for r in results.clos:
        used = {i.assessment for i in course.items if i.clo == r.clo.code}
        result = {None: "not measured against a target", True: "target met", False: "target not met"}
        clos.append(
            {
                "code": r.clo.code,
                "outcome": r.clo.text,
                "assessed_by": [names[a.id] for a in course.assessments if a.id in used],
                "target": percent(r.clo.target, "not provided"),
                "actual": percent(r.actual, "not available"),
                "achieved": r.achieved,
                "counted": r.counted,
                "result": result[r.met_target],
            }
        )
    return {
        "course": course.title,
        "students_started": results.started,
        "students_completed": results.completed,
        "grades": {k: v for k, v in results.distribution.items() if v},
        "pass_mark_for_an_outcome": percent(course.threshold, ""),
        "clos": clos,
    }


def fingerprint(course: Course, results: Results) -> str:
    text = json.dumps(facts(course, results), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def _schema(*names: str) -> dict:
    return {
        "type": "object",
        "properties": {n: {"type": "string"} for n in names},
        "required": list(names),
        "additionalProperties": False,
    }


def _prompt(task: str, data: dict) -> str:
    return f"{task}\n\nResults:\n{json.dumps(data, ensure_ascii=False, indent=1)}"


def places(course: Course, results: Results) -> list[Place]:
    data = facts(course, results)
    passed, failed = results.distribution["Pass"], results.distribution["Fail"]
    found = [
        Place(
            GRADES,
            f"{results.completed} of {results.started} students completed the course: "
            f"{passed} passed and {failed} failed.",
        )
    ]
    told = []  # what the model sees: words only, no figures
    for c in data["clos"]:
        lead = f"{c['achieved']} of {c['counted']} students counted achieved this outcome ({c['actual']})"
        ending = {"target met": "so it was met", "target not met": "so it was not met"}.get(c["result"])
        lead += f"; the target is {c['target']}, {ending}." if ending else f"; {c['result']}."
        told.append({k: c[k] for k in ("outcome", "assessed_by", "result")})
        task = (
            "next_step: suggest one teaching or assessment step for this outcome next time.\n"
            "question: ask the instructor one question that would help find the reason for this result."
        )
        found.append(
            Place(f"CLO {c['code']}", lead, _prompt(task, {"course": course.title, **told[-1]}),
                  _schema("next_step", "question"))
        )  # fmt: skip
    missed = [c["code"] for c in data["clos"] if c["result"] == "target not met"]
    if missed:
        lead = f"Outcomes that missed their target: {', '.join(missed)}."
    else:
        met = all(c["result"] == "target met" for c in data["clos"])
        lead = "Every outcome met its target." if met else ""
    task = "next_step: suggest the most useful step for teaching the whole course next time."
    outcomes = {"course": course.title, "outcomes": told}
    found.append(Place(RECOMMENDATIONS, lead, _prompt(task, outcomes), _schema("next_step")))
    if missed:
        task = (
            "Plan one improvement for the outcomes below.\n"
            "recommendation: what to improve.\nactions: what the instructor will do.\n"
            "support: what is needed from the department."
        )
        outcomes["outcomes"] = [t for t in told if t["result"] == "target not met"]
        found.append(
            Place(PLAN, "", _prompt(task, outcomes), _schema("recommendation", "actions", "support"))
        )
    return found


def _usable(place: Place, answer) -> bool:
    """Every field filled, and nothing meant for the report restates the results."""
    if not isinstance(answer, dict):
        return False
    texts = {n: answer.get(n) for n in place.schema["properties"]}
    if not all(isinstance(t, str) and t.strip() and not CONTROL.search(t) for t in texts.values()):
        return False
    return not any(CLAIM.search(t) for n, t in texts.items() if n != "question")


def suggest(
    found: list[Place], ask: Callable[[Place, int], dict | None]
) -> tuple[list[Row], list[str]]:
    """Ask for each place, twice at most. Returns the rows and the places left without one."""
    rows, dropped = [], []
    for place in found:
        a = {}
        if place.schema:
            a = next((x for n in range(2) if _usable(place, x := ask(place, n))), None)
            if a is None:
                dropped.append(place.name)
                continue
            a = {k: " ".join(a[k].split()) for k in place.schema["properties"]}
        text = f"{place.lead} {a.get('next_step') or a.get('recommendation', '')}".strip()
        rows.append(
            Row(place.name, text, a.get("actions", ""), a.get("support", ""),
                a.get("question", ""), place.lead)
        )  # fmt: skip
    return rows, dropped


def write_drafts(path: Path, rows: list[Row], mark: str, model: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for col, (head, width) in enumerate(zip(HEADS, WIDTHS, strict=True), 1):
        ws.column_dimensions[put(ws, 1, col, head, head=True).column_letter].width = width
    for n, r in enumerate(rows, 2):
        for col, value in enumerate((r.place, r.results, r.text, r.actions, r.support, r.question), 1):
            put(ws, n, col, value).alignment = Alignment(wrap_text=True, vertical="top")
    choice = DataValidation(type="list", formula1='"accept,reject"', allow_blank=True)
    choice.error = "Use accept or reject."
    choice.add("G2:G200")
    ws.add_data_validation(choice)
    ws.freeze_panes = "B2"

    guide = wb.create_sheet("Guide")
    put(guide, 1, 1, "How to use these drafts").font = Font(bold=True, size=14)
    for n, note in enumerate(NOTES, 2):
        put(guide, n, 1, note)
    head = len(NOTES) + 3
    for n, (name, value) in enumerate((("Model", model), ("Results fingerprint", mark)), head):
        put(guide, n, 1, name)
        put(guide, n, 2, value)
    guide.column_dimensions["A"].width = 95
    guide.column_dimensions["B"].width = 70
    fit_page(ws)
    fit_page(guide)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as f:  # "x" refuses an existing file: it may hold the instructor's edits
        wb.save(f)


def read_drafts(path: Path, course: Course, results: Results) -> Drafts:
    """The accepted rows, checked against the current results."""
    path = Path(path)
    try:
        wb = load_workbook(path)
        ws, guide = wb[SHEET], wb["Guide"]
        about = {r[0].value: r[1].value for r in guide.iter_rows(min_col=1, max_col=2)}
        heads = {c.value: c.column - 1 for c in ws[1]}
        columns = [heads[h] for h in HEADS]
        mark, model = about["Results fingerprint"], str(about["Model"])
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError([f"{path.name}: not a drafts file made by mateen draft."]) from None
    if mark != fingerprint(course, results):
        raise InputError(
            [f"{path.name}: these drafts were written for different results. Run mateen draft again."]
        )
    allowed = {GRADES, RECOMMENDATIONS, PLAN, *(f"CLO {c.code}" for c in course.clos)}
    problems, rows, seen = [], [], set()
    for cells in ws.iter_rows(min_row=2):
        place, _, text, actions, support, _, decision = (cells[i] for i in columns)

        def problem(cell, message: str) -> None:
            problems.append(f"{path.name} {SHEET}!{cell.coordinate}: {message}")

        word = str(decision.value or "").strip().lower()
        if word in ("", "reject"):
            continue
        if word != "accept":
            problem(decision, "Decision must be accept or reject.")
            continue
        name = str(place.value or "").strip()
        if name not in allowed:
            problem(place, "this is not a place in the report.")
        elif name in seen and name != PLAN:
            problem(place, "this place is accepted more than once.")
        seen.add(name)
        used = [text, actions, support] if name == PLAN else [text]
        for cell in used:
            if cell.data_type == "f":
                problem(cell, "contains a formula. Type the text instead.")
            elif not str(cell.value or "").strip():
                problem(cell, "is empty. Write the text, or set Decision to reject.")
            elif CONTROL.search(str(cell.value)):
                problem(cell, "contains a hidden control character. Retype the text.")
        rows.append(Row(name, *(str(c.value or "").strip() for c in used)))
    if problems:
        raise InputError(problems)
    return Drafts(tuple(rows), model)
