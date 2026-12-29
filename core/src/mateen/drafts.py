"""Suggested wording for the report: what the model is told, and the file the instructor reviews."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

from .assessment import Results
from .files import open_book, save_new, save_over
from .matrix import fit_page, put
from .model import Course, InputError, Row
from .propose import SLOTS
from .report import GRADES, PLAN, RECOMMENDATIONS, percent
from .review import CONTROL, Refused
from .steps import AR, ASK_AR, ASK_EN, EMPTY, EN, FIND, SHOWN, Step, kind

SHEET = "Drafts"
LONGEST = 22  # words of one thing that the model names
STRAY = re.compile(r"[^\W\d_a-zA-Z\u0600-\u06ff\u00c0-\u024f\u0370-\u03ff]|\b(students?|groups?)\b|طالب|طلاب|مجموعتان|مجموعتين", re.IGNORECASE)  # another script, or words about the class and not the subject
HEADS = ("Place", "Results", "Text", "Actions", "Needed Support", "Question for you", "Decision")
WIDTHS = (18, 26, 55, 34, 28, 34, 11)
NOTES = (
    "Mateen chose a teaching step for each outcome. The examples after it are from a model on your computer: check them. It saw the outcomes, not the results or any student data.",
    "Edit Text, Actions and Needed Support freely, then set Decision to accept or reject.",
    "Only accepted rows go into the report. A blank Decision counts as reject.",
    "Question for you is for your own thinking. It never goes into the report.",
    "If grades or the course file change the results, run mateen draft again.",
)
# Mateen states the results. A model that restates them gets them wrong, so any such wording is refused.
CLAIM = re.compile(
    r"\d|\b(majority|minority|(most|many|few|some|half)( of the)? students|percent(age)?"
    r"|targets?|unmet|not met|lack(s|ed|ing)?|failures?|failed|struggled|exceeded|achieved|(under)?performed|scored)\b"
    r"|\b(أغلب|أغلبية|غالبية|معظم|بعض الطلاب|كثير من الطلاب|نصف الطلاب|نسبة|النسبة|المستهدف|المستهدفة|لم|لن يتحقق|فشل|فشلوا|أخفق|إخفاق"
    r"|رسوب|تدني|انخفاض|قصور|ضعف|نقص|عجز)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Place:
    """One written field of the report: what Mateen states, and what the model may add."""

    name: str
    lead: str = ""
    prompt: str = ""
    schema: dict | None = None  # None: Mateen's sentence is enough
    outcome: str = ""
    least: int = 1  # how many of the named things are needed, and how many are used
    most: int = 2
    arabic: bool = False  # the language of the course
    added: str = ""  # Mateen's own suggestion after the lead, which the instructor may change. The model names things to use it with
    actions: str = ""
    support: str = ""
    question: str = ""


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


def _schema(find: str) -> dict:
    many = 2 if find == "pair" else 6  # more than is used: some repeat the outcome
    return {
        "type": "object",
        "properties": {"items": {"type": "array", "items": {"type": "string"}, "minItems": many, "maxItems": many}},
        "required": ["items"],
        "additionalProperties": False,
    }


def _is_arabic(course: Course) -> bool:
    text = " ".join([course.title, *(c.text for c in course.clos)])
    return len(re.findall("[ء-ي]", text)) > len(re.findall("[A-Za-z]", text))


def _clo_lead(c: dict, arabic: bool) -> str:
    if arabic:
        if not c["counted"]:
            return "لم يُحسب أي طالب في هذا الناتج، فلم يُقس."
        ending = {"target met": "فتحقق", "target not met": "فلم يتحقق"}.get(c["result"])
        lead = f"حقق هذا الناتج {c['achieved']} من أصل {c['counted']} من الطلاب المحسوبين ({c['actual']})"
        return lead + (f"؛ المستهدف {c['target']}، {ending}." if ending else "، وليس له مستهدف.")
    if not c["counted"]:
        return "No student was counted for this outcome, so it was not measured."
    ending = {"target met": "so it was met", "target not met": "so it was not met"}.get(c["result"])
    lead = f"{c['achieved']} of {c['counted']} students counted achieved this outcome ({c['actual']})"
    return lead + (f"; the target is {c['target']}, {ending}." if ending else f"; {c['result']}.")


def places(course: Course, results: Results) -> list[Place]:
    arabic = _is_arabic(course)
    data = facts(course, results)
    passed, failed = results.distribution["Pass"], results.distribution["Fail"]
    found = [
        Place(
            GRADES,
            f"أكمل المقرر {results.completed} من أصل {results.started}: نجح {passed} ورسب {failed}."
            if arabic
            else f"{results.completed} of {results.started} students completed the course: {passed} passed and {failed} failed.",
        )
    ]
    steps, used = (AR if arabic else EN), Counter()

    def step(c: dict) -> Step:
        """The next step for this kind of outcome, so that two outcomes of one kind do not get the same."""
        name = kind(c["code"], c["outcome"])
        used[name] += 1
        return steps[name][(used[name] - 1) % len(steps[name])]

    def task(c: dict, chosen: Step) -> str:
        """What the model sees: no figure, not even whether a target was met, and not the step: it would repeat it."""
        shown = SHOWN[chosen.find]
        outcome, items = shown[2:] if arabic else shown[:2]
        return (
            f"Name {FIND[chosen.find]}. Write in {'Arabic' if arabic else 'English'}.\n\n"
            f"Example, from another subject:\nOutcome: {outcome}\n{json.dumps({'items': items}, ensure_ascii=False)}\n\n"
            f"Course: {course.title}\nOutcome: {c['outcome']}"
        )

    def named(assessment: str) -> str:
        return assessment if arabic else f'"{assessment}"'  # the Arabic texts have their own marks

    asks, turn = (ASK_AR if arabic else ASK_EN), Counter()
    for c in data["clos"]:
        chosen = step(c)
        sort = "one" if len(c["assessed_by"]) == 1 else "missed" if c["result"] == "target not met" else "any"
        words = asks[sort] if sort == "one" else asks[sort][turn[sort] % len(asks[sort])]
        turn[sort] += 1
        question = words.format(named(c["assessed_by"][-1])) if c["assessed_by"] else ""
        found.append(Place(f"CLO {c['code']}", _clo_lead(c, arabic), task(c, chosen) if chosen.find else "", _schema(chosen.find) if chosen.find else None, c["outcome"], 2 if chosen.find == "pair" else 1, 3 if chosen.find == "ideas" else 2, added=chosen.what, question=question))
    missed = [c for c in data["clos"] if c["result"] == "target not met"]
    codes = [c["code"] for c in missed]
    once = [c["code"] for c in data["clos"] if len(c["assessed_by"]) == 1]
    if missed:
        lead = (f"النواتج التي لم تبلغ المستهدف: {'، '.join(codes)}." if arabic
                else f"Outcomes that missed their target: {', '.join(codes)}.")  # fmt: skip
    else:
        met = all(c["result"] == "target met" for c in data["clos"])
        lead = ("بلغت كل النواتج المستهدف." if arabic else "Every outcome met its target.") if met else ""
    found.append(Place(RECOMMENDATIONS, lead, added=_whole(bool(missed), once, arabic)))
    for c in missed:
        chosen = step(c)
        lead = f"الناتج {c['code']}:" if arabic else f"CLO {c['code']}:"
        act = chosen.act.format(named(c["assessed_by"][0]))
        found.append(Place(PLAN, lead, task(c, chosen) if chosen.find else "", _schema(chosen.find) if chosen.find else None, c["outcome"], 2 if chosen.find == "pair" else 1, 3 if chosen.find == "ideas" else 2, added=chosen.what, actions=act, support=chosen.support))
    return [replace(p, arabic=arabic) for p in found]


def _whole(missed: bool, once: list[str], arabic: bool) -> str:
    """The advice for the whole course follows from the plan of assessment, so it needs no model."""
    if arabic:
        first = ("قبل الفصل القادم، يُتأكد من أن الطلاب يتدربون على كل ناتج منها في القاعة مع ملاحظات على عملهم قبل أن يُقاس." if missed
                 else "يُكتب الآن ما نجح في تدريس المقرر، ويُسلَّم لمن يدرّسه في الفصل القادم.")  # fmt: skip
        return first + (f" ويُضاف قياس ثانٍ قصير لما يُقاس في تقييم واحد فقط: {'، '.join(once)}." if once else "")
    first = ("Before next term, check that students practise each of them in class, with comments on their work, before it is assessed." if missed
             else "Write down now what worked in teaching the course, and give it to whoever teaches it next.")  # fmt: skip
    return first + (f" Add a short second measure for what only one assessment measures: {', '.join(once)}." if once else "")


def _named(place: Place, answer) -> list[str]:
    """What the model named and can stand in the report: short, readable, more than the outcome itself, nothing about the results."""
    found = answer.get("items") if isinstance(answer, dict) else None
    if not isinstance(found, list) or not all(isinstance(x, str) and x.strip() and not CONTROL.search(x) for x in found):
        return []
    said, kept = _stems(place.outcome) | _stems(EMPTY), []
    for x in (" ".join(x.split()).rstrip(" .;؛").replace("اقتترح", "اقترح") for x in found):
        words = _stems(x)
        bad = CLAIM.search(x) or STRAY.search(x) or len(x.split()) > LONGEST or (place.arabic and not re.search("[ء-ي]", x))
        # A name needs one word that is new. A sentence that is mostly the outcome again says nothing.
        needed = len(words) / 2 if len(words) >= 4 else 1
        if not bad and len(words - said) >= needed and words not in (_stems(k) for k in kept):
            kept.append(x)
    return kept[: place.most] if len(kept) >= place.least else []


def _stems(text: str) -> set[str]:
    """The words of a text without the endings and the article, enough to see that two texts say the same."""
    words = re.findall(r"\w+", re.sub("[\u064b-\u0652\u0640]", "", text.lower()))
    return {re.sub(r"^(?:(?:و|ب|ل)?ال|ي)", "", w)[:5] for w in words if len(w) > 2}


def suggest(
    found: list[Place], ask: Callable[[Place, int], dict | None]
) -> list[Row]:
    """Ask for each place, twice at most. A step is whole without examples, when the model names nothing usable."""
    def one(place: Place) -> Row:
        named: list[str] = []
        for attempt in range(2 if place.schema else 0):
            if named := _named(place, ask(place, attempt)):
                break
        some = (f"مثلًا: {'؛ '.join(named)}." if place.arabic else f"For example: {'; '.join(named)}.") if named else ""
        text = " ".join(x for x in (place.lead, place.added, some) if x)
        return Row(place.name, text, place.actions, place.support, place.question, place.lead)

    with ThreadPoolExecutor(SLOTS) as pool:  # as many as the engine answers at once
        return list(pool.map(one, found))


def write_drafts(path: Path, rows: list[Row], mark: str, model: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for col, (head, width) in enumerate(zip(HEADS, WIDTHS, strict=True), 1):
        ws.column_dimensions[put(ws, 1, col, head, head=True).column_letter].width = width
    for n, r in enumerate(rows, 2):
        for col, value in enumerate((r.place, r.results, r.text, r.actions, r.support, r.question, None), 1):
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
    save_new(path, wb.save)  # refuses an existing file: it may hold the instructor's edits


def view_drafts(path: Path) -> list[dict]:
    """The suggestions for the page. All values are texts. lead: the sentence that Mateen computed, which is not the instructor's to type."""
    names = ("place", "results", "text", "actions", "support", "question", "decision")
    ws = open_book(path)[SHEET]
    rows = [
        {"row": r[0].row, **{n: str(c.value or "") for n, c in zip(names, r, strict=True)}}
        for r in ws.iter_rows(min_row=2, max_col=len(names)) if r[0].value
    ]  # fmt: skip
    return [r | dict(zip(("lead", "text"), _apart(r["results"], r["text"]), strict=True)) for r in rows]


def _apart(lead: str, text: str) -> tuple[str, str]:
    """The computed sentence and what follows it. When the text was written again in Excel it is all the instructor's."""
    return (lead, text[len(lead):].strip()) if lead and text.startswith(lead) else ("", text)


def decide(path: Path, row: int, decision: str, text: str, actions: str, support: str) -> None:
    """Write the instructor's wording and decision for one suggestion. The computed sentence before it stays."""
    wb = open_book(path)
    ws = wb[SHEET]
    if type(row) is not int or not 2 <= row <= ws.max_row or decision not in ("", "accept", "reject"):
        raise Refused
    words = [str(t or "").strip() for t in (text, actions, support)]
    if ws.cell(row, 1).value == PLAN and decision == "accept" and not words[0]:
        raise Refused  # the name of the outcome alone plans nothing
    if lead := _apart(*(str(ws.cell(row, c).value or "") for c in (2, 3)))[0]:
        words[0] = f"{lead} {words[0]}".strip()
    used = words if ws.cell(row, 1).value == PLAN else words[:1]
    if any(CONTROL.search(w) for w in words) or (decision == "accept" and not all(used)):
        raise Refused
    for col, value in zip((3, 4, 5, 7), (*words, decision), strict=True):
        put(ws, row, col, None)  # put leaves an empty value alone
        put(ws, row, col, value or None)
    save_over(path, wb.save)


def read_drafts(path: Path, course: Course, results: Results) -> Drafts:
    """The accepted rows, checked against the current results."""
    path = Path(path)
    try:
        wb = open_book(path)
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
