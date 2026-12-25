"""Read a course specification and question papers from Word files, by code alone.

Nothing is guessed: what is not found, or is found twice, stays empty for the instructor.
"""

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from docx import Document

from .model import InputError

MOST_BYTES = 200_000_000  # unpacked: a real course file is far smaller
LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٪", "01234567890123456789.%")
DIGITS = {**LATIN, **str.maketrans("أإآ", "ااا")}  # for comparing only: "السؤال الاول" is found too
LABELS = {
    "course title": "title", "اسم المقرر": "title", "عنوان المقرر": "title",
    "course code": "code", "رمز المقرر": "code",
    "program": "program", "البرنامج الأكاديمي": "program", "البرنامج": "program",
    "department": "department", "القسم العلمي": "department", "القسم": "department",
    "college": "college", "الكلية": "college",
    "institution": "institution", "المؤسسة": "institution", "الجامعة": "institution",
}  # fmt: skip
STOPS = ("version", "last revision date", "رقم النسخة", "تاريخ آخر مراجعة", "نسخة التوصيف")  # end a value, not read
_NAMES = "|".join(re.escape(n) for n in sorted((*LABELS, *STOPS), key=len, reverse=True))
LABEL = re.compile(rf"(?:^|(?<=[\s•]))({_NAMES})\s*:", re.IGNORECASE)
UNFILLED = re.compile(r"(enter|pick|choose|click|select) |اكتب|أدخل|اختر|[.…_\s]*$", re.IGNORECASE)
CODE = re.compile(r"(?:CLO\s*[-_]?\s*)?([123])\s*[.\-]\s*(\d+)", re.IGNORECASE)
DOMAINS = {"1": "knowledge", "2": "skills", "3": "values"}
DOMAIN_TITLE = re.compile(r"(knowledge|skills|values|المعرفة|المهارات|القيم)\b", re.IGNORECASE)
OUTCOME_HEAD = re.compile(r"learning outcome|نواتج التعلم|مخرجات التعلم|ناتج التعلم", re.IGNORECASE)
PLO_HEAD = re.compile(r"\bPLOs?\b|program|برنامج", re.IGNORECASE)
METHOD_HEAD = re.compile(r"assessment\s+method|(?:طرق|أساليب|طرائق)\s+(?:التقييم|التقويم)", re.IGNORECASE)
PERCENT_HEAD = re.compile(r"percent|%|weight|النسبة|الوزن", re.IGNORECASE)
TIME_HEAD = re.compile(r"timing|week|توقيت|أسبوع", re.IGNORECASE)
ACTIVITY_HEAD = re.compile(r"assessment|activit|task|أنشطة|التقييم|التقويم", re.IGNORECASE)
TOTAL_ROW = re.compile(r"(total|المجموع|الإجمالي|الاجمالي)\b", re.IGNORECASE)

ORDER = {w.replace("_", " "): n for words in (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen",
    "الاول الثاني الثالث الرابع الخامس السادس السابع الثامن التاسع العاشر الحادي_عشر الثاني_عشر الثالث_عشر الرابع_عشر الخامس_عشر",
) for n, w in enumerate(words.split(), 1)}  # fmt: skip
_WORDS = "|".join(w.replace(" ", r"\s+") for w in sorted(ORDER, key=len, reverse=True))
_NUMBER = rf"(?:(\d+)([a-zا-ي])?|({_WORDS}))(?!\w)"  # Q1, Q1a, السؤال الأول
NAMED = re.compile(rf"\s*(?:Q(?:uestion)?\s*(?:No)?\s*[.:#\-]?|السؤال\s*(?:رقم)?|س)\s*{_NUMBER}", re.IGNORECASE)
PLAIN = re.compile(r"\s*(\d{1,2})\s*[.):\-]\s*(?=\D)")
# "5 points in the plane" and "30 درجة مئوية" are not marks: these words count only before a bracket, a colon or the line's end.
_UNIT = r"(?:marks?(?!\w)|(?:points?|pts?|درج(?:ة|ه|ات)|علام(?:ة|ات))(?=\s*(?:[)\]:]|\.?\s*$)))"
MARKS = re.compile(rf"(?<![\d./])(\d+(?:\.\d+)?)\s*{_UNIT}|(?<!\w)(?:marks?|points?|الدرجة)\s*[:=]\s*(\d+(?:\.\d+)?)(?![\d./])",
                   re.IGNORECASE | re.MULTILINE)  # fmt: skip
MARK_WORDS = re.compile(r"(?<=[(\[])\s*(?:(درجت[اي]ن|علامت[اي]ن)|(?:درجة|علامة)\s+واحدة)\s*(?=[)\]])")  # "(درجتان)"
MARKED_CLO = re.compile(r"(?:CLOs?|مخرج|ناتج)(?:\s*التعلم)?\s*[:#_\-]?\s*((?:\d+\.\d+[\s,،&]*)+)", re.IGNORECASE)
QUESTION_HEAD = re.compile(r"question|السؤال|الأسئلة", re.IGNORECASE)
FORM_HEAD = re.compile(r"criteri|task|description|element|component|البند|المعيار|الوصف|المهمة|المهارة|العنصر", re.IGNORECASE)
BARE = re.compile(r"[(\[]\s*(\d+(?:\.\d+)?)\s*[)\]]\s*$", re.MULTILINE)  # "(6)" at the end of a line
PART = re.compile(r"\s*[(\[]?\s*(?:[a-h]|هـ|[أابجدهو])\s*[).\-\]]\s*(?=\w)", re.IGNORECASE)
MARK_HEAD = re.compile(r"mark|point|درجة|الدرجات", re.IGNORECASE)
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4"}  # "Assignment II" is Assignment 2
GENERIC = {"exam", "exams", "examination", "test", "tests", "group", "written", "the", "اختبار", "امتحان", "اختبارات"}


@dataclass(frozen=True)
class Found:
    value: str
    source: str


@dataclass(frozen=True)
class FoundClo:
    code: str
    domain: str
    text: str
    plo: str
    source: str
    methods: str = ""  # the cell that says which assessments measure it, as written


@dataclass(frozen=True)
class FoundAssessment:
    name: str
    weight: int | float | None
    source: str


@dataclass(frozen=True)
class Specification:
    course: dict[str, Found]
    clos: list[FoundClo]
    assessments: list[FoundAssessment]


@dataclass(frozen=True)
class Question:
    label: str
    assessment: str
    marks: int | float | None
    text: str
    source: str
    codes: tuple[str, ...] = ()  # outcomes written on the paper itself
    outcome: str = ""
    note: str = ""


# --- Word file to paragraphs and tables. python-docx skips text inside form fields and text boxes.


def _name(element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _value(element, name: str) -> str | None:
    return next((v for k, v in element.attrib.items() if k.endswith("}" + name)), None)


def _child(element, *path: str):
    for step in path:
        element = next((c for c in element if _name(c) == step), None)
        if element is None:
            return None
    return element


def _text(element) -> str:
    out = []
    for c in element:
        name = _name(c)
        if name == "t":
            out.append(c.text or "")
        elif name in ("tab", "br", "cr"):
            out.append("\t" if name == "tab" else "\n")
        elif name not in ("del", "Fallback", "txbxContent", "pPr", "rPr"):
            out.append(_text(c))
    return "".join(out)


def _boxes(element):
    for c in element:
        if _name(c) == "txbxContent":
            yield c
        elif _name(c) != "Fallback":
            yield from _boxes(c)


def _blocks(parent):
    for c in parent:
        name = _name(c)
        if name in ("p", "tbl"):
            yield name, c
            if name == "p":
                for box in _boxes(c):
                    yield from _blocks(box)
        elif name in ("sdt", "sdtContent", "ins", "customXml"):
            yield from _blocks(c)


def _inside(element, wanted: str):
    """Rows of a table or cells of a row, also when a form field wraps them."""
    for c in element:
        if _name(c) == wanted:
            yield c
        elif _name(c) in ("sdt", "sdtContent", "ins", "customXml"):
            yield from _inside(c, wanted)


def _cell(tc) -> str:
    parts = []
    for kind, block in _blocks(tc):
        parts.append(_text(block) if kind == "p" else "\n".join(" | ".join(r) for r in _rows(block)))
    return "\n".join(parts).strip()


def _rows(tbl) -> list[list[str]]:
    rows: list[list[str]] = []
    for tr in _inside(tbl, "tr"):
        row: list[str] = []
        for tc in _inside(tr, "tc"):
            text = _cell(tc)
            merge = _child(tc, "tcPr", "vMerge")
            if merge is not None and _value(merge, "val") != "restart" and rows and len(row) < len(rows[-1]):
                text = rows[-1][len(row)]  # the lower part of a tall cell
            span = _child(tc, "tcPr", "gridSpan")
            row += [text] * int((span is not None and _value(span, "val")) or 1)
        rows.append(row)
    return rows


def _open(path: Path):
    path = Path(path)
    if path.suffix.lower() != ".docx":
        raise InputError([f"{path.name}: open the file in Word and save it as .docx."])
    try:
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > MOST_BYTES:
                raise InputError([f"{path.name}: the file is too large."])
        return Document(str(path))
    except InputError:
        raise
    except Exception:  # python-docx and lxml raise many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as a Word file."]) from None


# --- The specification


def _clean(text: str) -> str:
    return " ".join(text.split())


def _identity(text: str) -> list[tuple[str, str]]:
    found = list(LABEL.finditer(text))
    ends = [m.start() for m in found[1:]] + [len(text)]
    out = []
    for m, end in zip(found, ends):
        value = re.split(r"[\t\n]", text[m.end() : end].strip(), maxsplit=1)[0].strip()
        if m[1].lower() in LABELS:
            out.append((LABELS[m[1].lower()], value))
    return out


def _amount(text: str) -> int | float | None:
    numbers = re.findall(r"\d+(?:\.\d+)?", text.translate(DIGITS))
    return _plain(numbers[0]) if len(numbers) == 1 else None


def _plain(number: str) -> int | float:
    return float(number) if "." in number and float(number) % 1 else int(float(number))


def _clo_rows(rows: list[list[str]], source: str) -> list[FoundClo]:
    for n, head in enumerate(rows[:3]):
        texts = [i for i, h in enumerate(head) if OUTCOME_HEAD.search(h) and not PLO_HEAD.search(h)]
        plos = [i for i, h in enumerate(head) if PLO_HEAD.search(h)]
        if texts and plos and len(set(head)) > 2:
            break
    else:
        return []
    how = next((i for i, h in enumerate(head) if METHOD_HEAD.search(h)), None)
    at, plo, out = texts[-1], plos[0], []  # the last one: "Outcome code" may stand before "Outcome"
    for r, row in enumerate(rows[n + 1 :], n + 2):
        if len(row) <= max(at, plo) or len(set(row)) == 1:
            continue  # a merged title of a domain, or an empty line
        codes = [m for c in row[: at + 1] if (m := CODE.fullmatch(c.translate(DIGITS).strip()))]
        text = _clean(row[at])
        if not text or (codes and int(codes[0][2]) == 0) or (not row[plo].strip() and DOMAIN_TITLE.match(text) and not codes):
            continue
        code = f"{codes[0][1]}.{codes[0][2]}" if codes else ""
        out.append(FoundClo(code, DOMAINS.get(code[:1], ""), text, _clean(row[plo]), f"{source}, row {r}",
                            row[how].strip() if how is not None and how < len(row) else ""))  # fmt: skip
    return out


def _assessment_rows(rows: list[list[str]], source: str) -> list[FoundAssessment]:
    for n, head in enumerate(rows[:3]):
        share = [i for i, h in enumerate(head) if PERCENT_HEAD.search(h)]
        names = [i for i, h in enumerate(head) if ACTIVITY_HEAD.search(h) and not TIME_HEAD.search(h) and i not in share]
        if share and names:
            break
    else:
        return []
    out = []
    for r, row in enumerate(rows[n + 1 :], n + 2):
        if len(row) <= max(share[0], names[0]):
            continue
        name = _clean(row[names[0]])
        if name and not any(TOTAL_ROW.match(c.strip()) for c in row):
            out.append(FoundAssessment(name, _amount(row[share[0]]), f"{source}, row {r}"))
    return out


def read_specification(path: Path) -> Specification:
    path = Path(path)
    course: dict[str, Found] = {}
    clos: list[FoundClo] = []
    assessments: list[FoundAssessment] = []

    def keep(field: str, value: str, source: str) -> None:
        value = _clean(value).rstrip(".")
        if value and not UNFILLED.match(value):
            course.setdefault(field, Found(value, source))

    paragraphs = tables = 0
    for kind, block in _blocks(_open(path).element.body):
        if kind == "p":
            paragraphs += 1
            for field, value in _identity(_text(block)):
                keep(field, value, f"{path.name}, paragraph {paragraphs}")
            continue
        tables += 1
        source, rows = f"{path.name}, table {tables}", _rows(block)
        clos = clos or _clo_rows(rows, source)
        assessments = assessments or _assessment_rows(rows, source)
        for r, row in enumerate(rows, 1):
            for i, cell in enumerate(row):
                field = LABELS.get(cell.strip().rstrip(":").strip().lower())
                if field and i + 1 < len(row) and row[i + 1].strip().rstrip(":").strip().lower() not in LABELS:
                    keep(field, row[i + 1], f"{source}, row {r}")
                for name, value in _identity(cell):
                    keep(name, value, f"{source}, row {r}")
    return Specification(course, clos, assessments)


# --- Question papers


def key_words(text: str, letters: dict = DIGITS) -> list[str]:
    """The words that tell one assessment from another: "Midterm exam 2" gives midterm, 2."""
    text = re.sub(r"\bmid[\s\-]+term", "midterm", text.translate(letters).lower())
    words = [re.sub(r"^ال(?=\w{3})", "", w) for w in re.findall(r"[^\W\d_]+|\d+", text)]
    return [ROMAN.get(w, w) for w in words if w not in GENERIC]


def _same(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))


def _assessment_in(text: str, names: list[str], file_name: bool = False) -> str:
    words = key_words(text)
    hits = [n for n in names if (own := key_words(n)) and all(any(_same(o, w) for w in words) for o in own)]
    if not hits:  # "Final exam" for "Final Theory Exam": its first word and its numbers are enough when no other has them
        hits = [n for n in names if (own := key_words(n)) and (file_name or _is_title(text, n))
                and all(any(_same(o, w) for w in words) for o in [own[0], *(o for o in own if o.isdigit())])]  # fmt: skip
    return hits[0] if len(hits) == 1 else ""


def measured_by(methods: str, names: list[str]) -> set[str] | None:
    """The assessments that an outcome's "assessment methods" cell names. None when any part of it is unclear."""
    own = {n: key_words(n) for n in names}
    found: set[str] = set()
    for part in re.split(r"[\n,،;؛]", re.sub(r"\([^)]*\)", " ", methods)):  # brackets only explain
        words = [w for w in key_words(part) if w not in ("and", "or", "و")]
        named, last = set(), None
        for w in words:
            if not any(_same(w, o) for o in sum(own.values(), [])):
                return None
            if w.isdigit():  # "Assignment 1 & 2": each number belongs to the word before it
                numbered = {n for n, o in own.items() if last and _same(o[0], last) and w in o}
                if not numbered:
                    return None
                named |= numbered
                continue
            last = w
        for at, w in enumerate(words):
            followed = at + 1 < len(words) and words[at + 1].isdigit()
            if not w.isdigit() and not followed:
                named |= {n for n, o in own.items() if o and _same(o[0], w) and not (named & {n})}
        if words and not named or not words and part.strip():
            return None
        found |= named
    return found or None


def _digits(text: str) -> str:
    """The text with 0-9 for every numeral, and for marks written in words."""
    return MARK_WORDS.sub(lambda m: f"{2 if m[1] else 1} درجة", text.translate(DIGITS))


def _is_title(text: str, name: str) -> bool:
    """A line that says nothing but the assessment's name, whole or short, with or without its share: "Final exam (40%)"."""
    rest = re.sub(r"\d+(?:\.\d+)?\s*%", "", MARKS.sub("", _digits(text)))
    words = key_words(rest)
    return bool(name and words) and all(any(_same(w, o) for o in key_words(name)) for w in words)


def _label(match) -> tuple[str, int]:
    """Q1, Q1a or Q11 from a match of NAMED or PLAIN, and its number."""
    number = int(match[1]) if match[1] else ORDER[_clean(match[3]).lower()]
    part = (match[2] or "").lower() if match.re is NAMED else ""
    return f"Q{number}{part}", number


def _numbering(p, doc) -> str | None:
    """Which automatic list a paragraph belongs to, when it is a first-level numbered one."""
    props = _child(p, "pPr", "numPr")
    if props is not None:
        level, number = _child(props, "ilvl"), _child(props, "numId")
        if number is None or _value(number, "val") == "0" or (level is not None and _value(level, "val") != "0"):
            return None
        return "list " + _value(number, "val")
    style = _style(p, doc)
    return style if re.fullmatch(r"List Number", style) else None


def _style(p, doc) -> str:
    style = _child(p, "pPr", "pStyle")
    if style is None:
        return ""
    return next((s.name or "" for s in doc.styles if s.style_id == _value(style, "val")), "")


def _question(label: str, assessment: str, lines: list[str], source: str, known: list[str], unread: str,
              marks: str | None = None, codes: str = "", note: str = "") -> Question:  # fmt: skip
    text = "\n".join(line.strip() for line in lines if line.strip())
    latin, notes = _digits(text), [note] if note else []
    if marks is not None:
        value = _amount(marks)
        notes += [] if value is not None else ["No marks found."]
    else:
        first_line, *others = latin.split("\n")
        others = [x for x in others if not TOTAL_ROW.match(x)]  # the total of the paper, not of this question
        every = [a or b for a, b in MARKS.findall("\n".join([first_line, *others]))]
        first = [a or b for a, b in MARKS.findall(first_line)]
        only = first if len(first) == 1 else every
        value = _plain(only[0]) if len(only) == 1 else None
        if value is None:
            notes.append(f"Several marks found: {', '.join(every)}." if every else "No marks found.")
    named = list(dict.fromkeys(re.findall(r"\d+\.\d+", " ".join(MARKED_CLO.findall(latin)) + " " + codes.translate(DIGITS))))
    strange = [c for c in named if c not in known]
    if strange:
        notes.append(f"The paper names outcome {', '.join(strange)}, which is not in the specification.")
    if len(named) > 1:
        notes.append(f"The paper names more than one outcome: {', '.join(named)}. Split the question into parts, each with its marks.")
    if unread:
        notes.append(f"Has {unread}. Mateen reads text only: compare it with the paper.")
    outcome = named[0] if len(named) == 1 and not strange else ""
    return Question(label, assessment, value, text, source, tuple(named), outcome, " ".join(notes))


def _marks(lines: list[str], bare: bool) -> list[str]:
    text = _digits("\n".join(lines))
    return [a or b for a, b in MARKS.findall(text)] or (BARE.findall(text) if bare else [])


def _parts(q: dict, bare: bool) -> list[dict]:
    """A question whose parts (a), (b) each have marks becomes one question for each part, with the shared text before it."""
    lines = q["lines"]
    starts = [n for n, line in enumerate(lines) if n and PART.match(line)]
    shared = lines[: starts[0]] if starts else lines
    parts = [lines[a:b] for a, b in zip(starts, [*starts[1:], len(lines)])]
    marks = [_marks([x for x in part if not TOTAL_ROW.match(x)], bare) for part in parts]
    whole = _marks(shared, bare)
    if len(parts) < 2 or any(len(m) != 1 for m in marks) or (whole and [_plain(x) for x in whole] != [sum(_plain(m[0]) for m in marks)]):
        only = _marks(lines[:1], True) or _marks(lines, True)
        return [{**q, "marks": only[0]} if bare and not _marks(lines, False) and len(only) == 1 else q]
    return [{**q, "label": f"{q['label']}{'abcdefgh'[n]}", "lines": [*shared, *part], "marks": m[0], "note": q["note"] if not n else ""}
            for n, (part, m) in enumerate(zip(parts, marks, strict=True))]  # fmt: skip


def _unread(block) -> str:
    names = {_name(e) for e in block.iter()}
    kinds = [w for w, tags in (("an equation", {"oMath"}), ("a picture", {"drawing", "pict", "object"})) if names & tags]
    return " and ".join(kinds)


def _question_table(rows: list[list[str]], form: bool) -> tuple[int, int, int | None, int | None] | None:
    """Columns of question, marks, label and outcome when the table is a list of questions, or a marking form."""
    head = rows[0] if rows else []
    marks = [i for i, h in enumerate(head) if MARK_HEAD.search(h)]
    clos = [i for i, h in enumerate(head) if re.search(r"\bCLOs?\b", h, re.IGNORECASE) or OUTCOME_HEAD.search(h)]
    texts = [i for i, h in enumerate(head) if QUESTION_HEAD.search(h) and i not in marks and i not in clos]
    if form and not texts:
        texts = [i for i, h in enumerate(head) if FORM_HEAD.search(h) and i not in marks and i not in clos]
    if not marks or not texts:
        return None
    # "Question No. | Question | Marks": the last heading that says question holds the text
    return texts[-1], marks[0], 0 if texts[-1] > 0 else None, clos[0] if clos else None


def read_questions(path: Path, assessments: list[str], codes: list[str]) -> list[Question]:
    """Every question of a paper in order. Text after a question's first line belongs to it until the next one."""
    path = Path(path)
    doc = _open(path)
    blocks = list(_blocks(doc.element.body))
    texts = [_text(b).translate(DIGITS) if kind == "p" else "" for kind, b in blocks]
    # One way of numbering per file, the clearest that it uses, so that steps and choices are not questions.
    lists = [_numbering(b, doc) if kind == "p" else None for kind, b in blocks]
    main_list = next((x for x in lists if x), None)
    if any(NAMED.match(t) for t in texts):
        starts = [NAMED.match(t) for t in texts]
    elif any(PLAIN.match(t) for t in texts):
        starts = [PLAIN.match(t) for t in texts]
    else:
        starts = [bool(main_list) and x == main_list for x in lists]

    out: list[Question | dict] = []
    current: dict | None = None
    from_name = section = _assessment_in(path.stem, assessments, file_name=True)
    paragraphs = tables = automatic = last = 0

    def close() -> None:
        nonlocal current
        if current:
            current["unread"] = " and ".join(sorted(current["unread"]))
            out.append(current)
        current = None

    for (kind, block), start in zip(blocks, starts, strict=True):
        if kind == "p":
            paragraphs += 1
            text = _text(block)
            if not start:
                heading = _style(block, doc).lower().startswith(("heading", "title"))
                title = _assessment_in(text, assessments) if heading or (not out and not current and not from_name) else ""
                if not title and not from_name and len(text) < 80:
                    named = _assessment_in(text, assessments)
                    title = named if _is_title(text, named) else ""
                if title and (heading or len(text) < 80):
                    close()
                    section, automatic, last = title, 0, 0
                    continue
            else:
                close()
                automatic += 1
                label, number = (f"Q{automatic}", automatic) if start is True else _label(start)
                missed = f"Question {last + 1} was not found before this one. Compare with the paper." if number > last + 1 else ""
                last = number
                current = {"label": label, "assessment": section, "lines": [], "unread": set(),
                           "source": f"{path.name}, paragraph {paragraphs}", "note": missed}  # fmt: skip
            if current:
                current["lines"].append(text)
                current["unread"] |= {_unread(block)} - {""}
            continue
        tables += 1
        rows = _rows(block)
        columns = _question_table(rows, form=current is None)
        if columns is None:
            if current:
                current["lines"] += [" | ".join(row) for row in rows]
                current["unread"] |= {_unread(block)} - {""}
            continue
        at, marks, label, clo = columns
        asked = [row[at].translate(DIGITS).strip().rstrip(".):") for row in rows[1:] if at < len(row)]
        if all(not x or x.isdigit() or NAMED.fullmatch(x) or TOTAL_ROW.match(x) for x in asked):
            continue  # the cover's table of marks: it names the questions but does not ask them
        close()
        for r, (row, tr) in enumerate(zip(rows[1:], list(_inside(block, "tr"))[1:], strict=True), 2):
            if len(row) < len(rows[0]) or not row[at].strip() or any(TOTAL_ROW.match(c.strip()) for c in row):
                continue
            name = _clean(row[label]).translate(LATIN) if label is not None else str(r - 1)
            number = NAMED.fullmatch(name.translate(DIGITS).rstrip(".):")) or re.fullmatch(r"(\d+)", name.rstrip(".):"))
            if number:
                name = _label(number)[0]
            out.append(_question(name, section, [row[at]], f"{path.name}, table {tables}, row {r}", codes, _unread(tr),
                                 row[marks], row[clo] if clo is not None else ""))  # fmt: skip
    close()
    if not out:
        raise InputError([f"{path.name}: no questions were found. Start each one with a number, such as Q1 or السؤال الأول."])
    unmarked = [q["lines"] for q in out if isinstance(q, dict) and not _marks(q["lines"], False)]
    bare = all(_marks(lines, True) for lines in unmarked)  # one without a number, and "(2)" may be an equation
    return [x for q in out for x in ([_question(known=codes, **p) for p in _parts(q, bare)] if isinstance(q, dict) else [q])]
