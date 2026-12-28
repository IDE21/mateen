"""Fill in the official course report form (TP-154) from an empty Word copy that the instructor has.

Tables and cells are found by their headings, in English or Arabic, so a form that carries the college's own logo works.
What Mateen does not know is marked in yellow and named, never guessed. The empty copy itself is not changed.
"""

import datetime
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .assessment import Results
from .intake import _open
from .model import Course, InputError, Row
from .report import GRADES, PLAN, RECOMMENDATIONS, is_arabic, percent, report_filename, set_bidi, untaught

LEFT = {"en": "[To be completed by the instructor]", "ar": "[يكمله أستاذ المقرر]"}
WORDS = {
    "en": {"unmeasured": "N/A", "none": "None", "covered": "All topics were covered", "first": "First offering of this course"},
    "ar": {"unmeasured": "لم يُقَس", "none": "لا يوجد", "covered": "غُطّيت كل الموضوعات", "first": "أول مرة يُقدَّم فيها المقرر"},
}
TERMS = {"first": "الأول", "second": "الثاني", "third": "الثالث", "summer": "الصيفي"}
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
HINTS = ("اكتبهنا",)


def _key(text: str) -> str:
    """A heading without what changes between copies: spaces, marks, vowels and the ways to write alef and teh."""
    text = re.sub(r"[\u0640\u064b-\u0652]", "", text.casefold())
    text = text.translate(str.maketrans("أإآةى", "اااهي"))
    return re.sub(r"[^\w+]|_", "", text)


def _keys(names: dict[str, tuple[str, str]]) -> dict[str, str]:
    return {_key(word): field for field, pair in names.items() for word in pair}


ABOUT = _keys({
    "title": ("Course Title", "اسم المقرر"), "code": ("Course Code", "رمز المقرر"), "department": ("Department", "القسم العلمي"),
    "program": ("Program", "البرنامج الأكاديمي"), "college": ("College", "الكلية"), "institution": ("Institution", "المؤسسة"),
    "academic_year": ("Academic Year", "العام الدراسي"), "semester": ("Semester", "الفصل الدراسي"),
    "instructor": ("Course Instructor", "أستاذ المقرر"), "coordinator": ("Course Coordinator", "منسق المقرر"),
    "location": ("Location", "مكان تقديم المقرر"), "sections": ("Number of Section(s)", "عدد الشعب"),
    "started": ("Number of Students (Starting the Course)", "عدد الطلاب (الذين بدأوا المقرر)"),
    "completed": ("Number of Students (Completed the Course)", "عدد الطلاب (الذين أنهوا المقرر)"),
    "date": ("Report Date", "تاريخ إعداد التقرير"),
})  # fmt: skip
NEEDED = {"title", "code", "started", "completed"}
OF_THE_COLLEGE = {"department", "program", "college", "institution"}  # the same for every course, so a college may write them once
COUNTS = _keys({
    "A+": ("A+", "أ+"), "A": ("A", "أ"), "B+": ("B+", "ب+"), "B": ("B", "ب"), "C+": ("C+", "ج+"), "C": ("C", "ج"), "D+": ("D+", "د+"), "D": ("D", "د"),
    "F": ("F", "هـ"), "Denied": ("Denied Entry", "محروم"), "In Progress": ("In Progress", "مستمر"), "Incomplete": ("Incomplete", "غير مكتمل"),
    "Pass": ("Pass", "ناجح"), "Fail": ("Fail", "راسب"), "Withdrawn": ("Withdrawn", "منسحب"),
})  # fmt: skip
CLOS = {"clo": ("courselearningoutcomes", "نواتجتعلمالمقرر"), "plo": ("relatedplo", "رمزناتجالتعلم"), "methods": ("assessmentmethod", "طرقالتقييم")}
DOMAINS = {"knowledge": ("knowledge", "المعرفه"), "skills": ("skills", "المهارات"), "values": ("values", "القيم")}
TOPICS = {"topic": ("topic", "الموضوعات"), "reason": ("reason", "اسباب"), "impact": ("extent", "مديتاثير"), "instead": ("compensating", "الاجراءاتالتعويضيه")}
LAST = {"action": ("action", "التحسين"), "share": ("percentage", "ماتمتحقيقه"), "comment": ("comment", "تعليق")}
PLANS = {"text": ("recommendation", "التوصيات"), "actions": ("action", "الاجراءات"), "support": ("neededsupport", "الدعمالمطلوب")}


class Filled(InputError):
    """The form of this course or of another one, not an empty copy."""


def form_filename(course: Course) -> str:
    return f"TP-154 draft - {report_filename(course)}"


# --- Finding the places


def _text(element) -> str:
    return "".join(t.text or "" for t in element.iter(qn("w:t")))


def _cells(row) -> list:
    return row.findall(qn("w:tc"))


def _rows(table) -> list[list]:
    return [_cells(r) for r in table.findall(qn("w:tr"))]


def _columns(table, names: dict[str, tuple[str, str]]) -> dict[str, int] | None:
    """Which column each heading of the first row is, when all of them are there."""
    rows = _rows(table)
    heads = [_key(_text(c)) for c in rows[0]] if rows else []
    at = {field: next((n for n, h in enumerate(heads) if h.startswith(starts)), None) for field, starts in names.items()}
    return at if len(heads) == len(names) and None not in at.values() else None


def _below(table) -> list:
    """The rows under the headings. A heading may cover two rows."""
    return [r for r in table.findall(qn("w:tr"))[1:] if r.find(f"{qn('w:tc')}/{qn('w:tcPr')}/{qn('w:vMerge')}") is None]


@dataclass
class _Places:
    tongue: str
    about: dict[str, object]  # the cell of each fact
    counts: dict[str, tuple[object, object]]  # number and percentage
    groups: dict[str, tuple[object, list]]  # the title row of each domain, and the rows under it
    topics: tuple[dict[str, int], list]
    last: tuple[dict[str, int], list]
    plan: tuple[dict[str, int], list]
    boxes: tuple[object, object, object]  # comment on the grades, recommendations, evaluation by the students


def _about(table) -> dict[str, object] | None:
    found = {}
    for cell in (c for row in _rows(table) for c in row):
        if field := ABOUT.get(_key(_text(cell).split(":", 1)[0])):
            found[field] = cell
    return found if NEEDED <= set(found) else None


def _counts(table) -> dict[str, tuple[object, object]] | None:
    rows = _rows(table)
    for n, heads in enumerate(rows[:-2]):
        at = {field: i for i, c in enumerate(heads) if (field := COUNTS.get(_key(_text(c))))}
        if len(at) == len(set(COUNTS.values())) and len(heads) == len(rows[n + 1]) == len(rows[n + 2]):
            return {field: (rows[n + 1][i], rows[n + 2][i]) for field, i in at.items()}
    return None


def _groups(table) -> dict[str, tuple[object, list]] | None:
    rows = table.findall(qn("w:tr"))
    heads = [_key(_text(c)) for c in _cells(rows[0])] if rows else []
    if not all(any(h.startswith(starts) for h in heads) for starts in CLOS.values()):
        return None
    found, under = {}, None
    for row in _below(table):
        cells = _cells(row)
        if len(cells) == 2:
            name = _key(_text(cells[1]))
            domain = next((d for d, starts in DOMAINS.items() if name.startswith(starts)), None)
            under = []
            if domain:
                found[domain] = row, under
        elif len(cells) == 7 and under is not None:
            under.append(row)
        else:
            return None
    return found if set(found) == set(DOMAINS) and all(rows for _, rows in found.values()) else None


def _find(path: Path):
    """The open document and its places."""
    path = Path(path)
    wrong = InputError([f"{path.name}: this is not the course report form (TP-154) in Word, or its tables were changed. Choose an empty copy of it."])
    if path.suffix.lower() != ".docx":
        raise wrong
    doc = _open(path)
    tables = [t._tbl for t in doc.tables]
    at, found, start = {}, {}, 0
    looks: dict[str, Callable] = {
        "about": _about, "counts": _counts, "groups": _groups, "topics": lambda t: _columns(t, TOPICS), "last": lambda t: _columns(t, LAST), "plan": lambda t: _columns(t, PLANS),
    }  # fmt: skip
    for name, look in looks.items():  # in the order of the form
        for n in range(start, len(tables)):
            if (place := look(tables[n])) is not None:
                at[name], found[name], start = n, place, n + 1
                break
        else:
            raise wrong
    boxes = []
    for first, then in (("counts", "groups"), ("groups", "topics"), ("last", "plan")):
        single = [rows[0][0] for t in tables[at[first] + 1 : at[then]] if len(rows := _rows(t)) == 1 and len(rows[0]) == 1]
        if len(single) != 1:
            raise wrong
        boxes += single
    under = {name: _below(tables[at[name]]) for name in ("topics", "last", "plan")}
    if not all(under.values()):
        raise wrong
    tongue = "ar" if is_arabic(_text(found["about"]["title"])) else "en"
    places = _Places(tongue, found["about"], found["counts"], found["groups"], (found["topics"], under["topics"]), (found["last"], under["last"]), (found["plan"], under["plan"]), tuple(boxes))

    empty = [c for pair in places.counts.values() for c in pair] + boxes
    empty += [c for rows in under.values() for r in rows for c in _cells(r)]
    empty += [c for _, rows in places.groups.values() for r in rows for c in _cells(r)[1:]]
    written = [field for field, cell in places.about.items() if field not in OF_THE_COLLEGE and _written(field, cell)]
    if written or any(_text(c).strip() for c in empty):
        raise Filled([f"{path.name}: this form is already filled in. Choose an empty copy of it."])
    return doc, places


def check_form(path: Path) -> None:
    """Problems now, when the file is chosen, and not after the work."""
    _find(path)


# --- Writing in them


def _is_hint(element) -> bool:
    """What the form shows until something is written."""
    if element.tag == qn("w:sdt"):
        return element.find(f"{qn('w:sdtPr')}/{qn('w:showingPlcHdr')}") is not None
    return element.tag == qn("w:r") and _key(_text(element)) in HINTS


def _written(field: str, cell) -> bool:
    if field == "location":
        return "☒" in _text(cell)
    said = "".join(_text(e) for p in cell.findall(qn("w:p")) for e in p if not _is_hint(e))
    return bool(said.partition(":")[2].strip())


def _run(like, text: str, tongue: str, drop: tuple[str, ...] = ()):
    """A run with the letters of the form. like: the run properties to follow, or None."""
    r = OxmlElement("w:r")
    if like is not None:
        properties = deepcopy(like)
        for tag in ("w:rStyle", "w:b", "w:bCs", "w:rtl", *drop):
            for e in properties.findall(qn(tag)):
                properties.remove(e)
        properties.tag = qn("w:rPr")
        r.append(properties)
    run = Run(r, None)
    run.text = text
    if is_arabic(text):
        run.font.rtl = True
    if text == LEFT[tongue]:
        run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return r


def _put(cell, text: str, tongue: str, on_dark: bool = False) -> None:
    """The whole of an empty cell. The form sets some of them to white letters, also on a light ground."""
    first, *others = cell.findall(qn("w:p"))
    for p in others:
        cell.remove(p)
    for e in list(first):
        if e.tag != qn("w:pPr"):
            first.remove(e)
    first.append(_run(first.find(f"{qn('w:pPr')}/{qn('w:rPr')}"), text, tongue, () if on_dark else ("w:color",)))
    if "\n" in text and Paragraph(first, None).alignment != WD_ALIGN_PARAGRAPH.CENTER:
        Paragraph(first, None).alignment = WD_ALIGN_PARAGRAPH.LEFT  # where a line begins, also in Arabic. A form set to both sides would stretch each line
    now = first.find(f"{qn('w:pPr')}/{qn('w:bidi')}")
    if is_arabic(text) and now is None:
        set_bidi(first)
    elif not is_arabic(text) and re.search(r"[^\W\d_]", text) and now is not None:
        now.getparent().remove(now)


def _narrow(cell) -> None:
    """A share in a column made for one digit: small letters, and no room lost at the sides."""
    properties = cell.get_or_add_tcPr()
    for old in properties.findall(qn("w:tcMar")):
        properties.remove(old)
    margins = OxmlElement("w:tcMar")
    for side in ("w:left", "w:right"):
        e = OxmlElement(side)
        e.set(qn("w:w"), "0")
        e.set(qn("w:type"), "dxa")
        margins.append(e)
    after = [e for e in properties if e.tag in {qn(f"w:{n}") for n in ("textDirection", "tcFitText", "vAlign", "hideMark")}]
    after[0].addprevious(margins) if after else properties.append(margins)
    p = cell.find(qn("w:p"))
    Paragraph(p, None).alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in p.iter(qn("w:r")):
        run = Run(r, None)
        run.font.size = Pt(7.5)
        for old in r.rPr.findall(qn("w:szCs")):
            r.rPr.remove(old)
        size = OxmlElement("w:szCs")
        size.set(qn("w:val"), "15")
        r.rPr.find(qn("w:sz")).addnext(size)


def _answer(cell, text: str, tongue: str) -> None:
    """After the label of a cell, in place of the hint."""
    p = next(p for p in cell.findall(qn("w:p")) if ":" in _text(p))
    like = p.find(f"{qn('w:r')}/{qn('w:rPr')}")
    new = _run(like, text, tongue)
    hints = [e for e in p if _is_hint(e)]
    if hints:
        hints[0].addprevious(new)
        for e in hints:
            p.remove(e)
    else:
        p.append(new)


def _tick(cell, place: str | None, tongue: str) -> bool:
    """The box of the main campus or of a branch. Returns whether it is clear which."""
    said = _key(place or "")
    branch = "branch" in said or "فرع" in said
    main = "main" in said or "المقرالرئيس" in said or said in ("الرئيسي", "الرئيس")
    marks = [t for t in cell.iter(qn("w:t")) if "☐" in (t.text or "")]
    p = cell.findall(qn("w:p"))[-1]
    like = p.find(f"{qn('w:r')}/{qn('w:rPr')}")
    if branch == main or len(marks) != 2:
        p.append(_run(like, f" {place} " if place else " ", tongue))
        p.append(_run(like, LEFT[tongue], tongue))
        return False
    mark = marks[1 if branch else 0]
    mark.text = mark.text.replace("☐", "☒")
    for box in mark.iterancestors(qn("w:sdt")):
        for checked in box.iter(f"{W14}checked"):
            checked.set(f"{W14}val", "1")
    name = " ".join(re.sub(r"(?i)\bbranch\b|\bفرع\b", " ", place).split()).strip(" -:،,")
    if branch and name:
        for t in cell.iter(qn("w:t")):
            t.text = re.sub(r"\.{3,}|…", "", t.text or "")
        p.append(_run(like, f" {name}", tongue))
    return True


def _enough(rows: list, count: int) -> list:
    """As many rows as needed, more of the same kind when the form has fewer."""
    rows = list(rows)
    while len(rows) < count:
        new = deepcopy(rows[-1])
        for e in new.iter():
            for name in ("paraId", "textId"):  # Word wants each of these only once
                e.attrib.pop(W14 + name, None)
        for tag in ("w:bookmarkStart", "w:bookmarkEnd"):
            for e in list(new.iter(qn(tag))):
                e.getparent().remove(e)
        rows[-1].addnext(new)
        rows.append(new)
    return rows


def _term(text: str, tongue: str) -> str:
    said = _key(text)
    for english, arabic in TERMS.items():
        if said in (english, _key(arabic)):
            return arabic if tongue == "ar" else english.title()
    return text


def fill_form(form: Path, path: Path, course: Course, results: Results, accepted: tuple[Row, ...] = ()) -> list[str]:
    """Write the filled copy to path. Returns the places left to the instructor, in the order of the form."""
    doc, places = _find(form)
    tongue, facts, wording = places.tongue, course.report, {r.place: r.text for r in accepted}
    words, left = WORDS[tongue], []

    def known(value: str | None, place: str) -> str:
        if value:
            return value
        if place not in left:
            left.append(place)
        return LEFT[tongue]

    values = {
        "title": course.title, "code": course.code, "department": course.department, "program": course.program, "college": course.college,
        "institution": course.institution, "academic_year": course.academic_year, "semester": _term(course.semester, tongue),
        "instructor": course.instructor, "coordinator": course.coordinator, "location": facts.location, "sections": facts.sections and str(facts.sections),
        "started": str(results.started), "completed": str(results.completed), "date": (facts.date or datetime.date.today()).isoformat(),
    }  # fmt: skip
    for field, value in values.items():
        if (cell := places.about.get(field)) is None:
            continue
        if field == "location":
            if not _tick(cell, value, tongue):
                left.append(field)
        elif not _written(field, cell):
            _answer(cell, known(value, field), tongue)

    for name, (number, share) in places.counts.items():
        n = results.distribution[name]
        _put(number, str(n), tongue)
        _put(share, percent(Fraction(n, results.started) if results.started else None, ""), tongue)
        _narrow(share)
    comment, advice, evaluation = places.boxes
    _put(comment, known(wording.get(GRADES), GRADES), tongue)

    names = {a.id: a.name for a in course.assessments}
    for domain in DOMAINS:
        _, rows = places.groups[domain]
        group = [r for r in results.clos if r.clo.domain == domain]
        needed = max(len(group), 1)
        rows = _enough(rows, needed)
        for row in rows[needed:]:
            row.getparent().remove(row)
        if not group:
            for cell in _cells(rows[0]):
                _put(cell, "", tongue)
        for r, row in zip(group, rows, strict=False):
            clo, used = r.clo, {i.assessment for i in course.items if i.clo == r.clo.code}
            line = (
                clo.code,
                clo.text + (f"\n{clo.standard}" if clo.standard else ""),
                known(clo.plo, f"PLO {clo.code}"),
                ("، " if tongue == "ar" else ", ").join(names[a.id] for a in course.assessments if a.id in used),
                known(percent(clo.target, ""), f"target {clo.code}"),
                percent(r.actual, words["unmeasured"]),
                known(wording.get(f"CLO {clo.code}"), f"CLO {clo.code}"),
            )
            for n, (cell, text) in enumerate(zip(_cells(row), line, strict=True)):
                _put(cell, text, tongue, on_dark=n == 0)
    _put(advice, known(wording.get(RECOMMENDATIONS), RECOMMENDATIONS), tongue)

    missed, told = untaught(facts.topics)
    topics = [{f: known(getattr(t, f), "topics") for f in TOPICS} for t in missed]
    if not told:
        topics.append({f: known(None, "topics") for f in TOPICS})
    _lines(places.topics, topics or [{"topic": words["none"], "reason": words["covered"], "impact": "-", "instead": "-"}], tongue)

    if facts.first_offering:
        earlier = [{"action": words["none"], "share": "-", "comment": words["first"]}]
    else:
        earlier = [
            {"action": a.action, "share": percent(a.achieved, "") or known(None, "last"), "comment": known(a.comment, "last")} for a in facts.previous_actions
        ] or [dict.fromkeys(LAST, known(None, "last"))]
    _lines(places.last, earlier, tongue)
    _put(evaluation, known(facts.student_evaluation, "evaluation"), tongue)
    plan = [{"text": r.text, "actions": known(r.actions, PLAN), "support": known(r.support, PLAN)} for r in accepted if r.place == PLAN]
    _lines(places.plan, plan or [dict.fromkeys(PLANS, known(None, PLAN))], tongue)
    doc.save(str(path))
    return left


def _lines(place: tuple[dict[str, int], list], lines: list[dict[str, str]], tongue: str) -> None:
    columns, rows = place
    for line, row in zip(lines, _enough(rows, len(lines)), strict=False):
        cells = _cells(row)
        for field, text in line.items():
            _put(cells[columns[field]], text, tongue)
