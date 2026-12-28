"""Read a course specification and question papers from Word, PDF and Excel files, by code alone.

Nothing is guessed: what is not found, or is found twice, stays empty for the instructor.
"""

import re
from string import ascii_lowercase
from dataclasses import dataclass, field, replace
from pathlib import Path

from docx import Document

from .files import TooLarge, check_size
from .model import InputError
from .office import BOOKS, book_as_document

LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٪", "01234567890123456789.%")
DIGITS = {**LATIN, **str.maketrans("أإآ", "ااا"), **dict.fromkeys(range(0x64B, 0x653))}  # for comparing only: "السؤال الاول" is found too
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
TOPIC_HEAD = re.compile(r"(?:list\s+of\s+|course\s+)?topics?(?:\s+to\s+be\s+covered)?|(?:قائمة\s+)?(?:الموضوعات|المواضيع|الموضوع|موضوعات المقرر)", re.IGNORECASE)
HOUR_HEAD = re.compile(r"hours?\b|weeks?\b|ساعات|الساعات|أسبوع|الأسابيع", re.IGNORECASE)
ACTIVITY_HEAD = re.compile(r"assessment|activit|task|أنشطة|التقييم|التقويم", re.IGNORECASE)
TOTAL_ROW = re.compile(r"(total|المجموع|الإجمالي|الاجمالي)\b", re.IGNORECASE)

ORDER = {w.replace("_", " "): n for words in (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen",
    "الاول الثاني الثالث الرابع الخامس السادس السابع الثامن التاسع العاشر الحادي_عشر الثاني_عشر الثالث_عشر الرابع_عشر الخامس_عشر",
) for n, w in enumerate(words.split(), 1)}  # fmt: skip
_WORDS = "|".join(w.replace(" ", r"\s+") for w in sorted(ORDER, key=len, reverse=True))
_NUMBER = rf"(?:(\d+)([a-zا-ي])?|({_WORDS}))(?!\w)"  # Q1, Q1a, السؤال الأول
NAMED = re.compile(rf"\s*(?:Q(?:uestion)?\s*(?:No)?\s*[.:#\-]?|السؤال\s*(?:رقم)?|س)\s*(?:[(\[]\s*(?=[^\W_]+(?:\s+عشر)?\s*[)\]]))?{_NUMBER}", re.IGNORECASE)
PLAIN = re.compile(r"\s*(\d{1,2})\s*[.):\-]\s*(?=\D)")
# "5 points in the plane" and "30 درجة مئوية" are not marks: these words count only before a bracket, a colon or the line's end.
_UNIT = r"(?:marks?(?!\w)|(?:points?|pts?|درج(?:ة|ه|ات)|علام(?:ة|ات))(?=\s*(?:[)\]:]|\.?\s*$)))"
MARKS = re.compile(rf"(?<![\d./])(\d+(?:\.\d+)?)\s*{_UNIT}|(?<!\w)(?:marks?|points?|الدرجة)\s*[:=]\s*(\d+(?:\.\d+)?)(?![\d./])",
                   re.IGNORECASE | re.MULTILINE)  # fmt: skip
HALVES = {"¼": ".25", "½": ".5", "¾": ".75"}
_NAMED_NUMBERS = {"ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9, "عشر": 10, "عشرون": 20, "عشرين": 20,
                  "ثلاثون": 30, "ثلاثين": 30, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                  "twelve": 12, "fifteen": 15, "twenty": 20, "one": 1, "two": 2}  # fmt: skip
NUMBER_WORDS = re.compile(rf"(?<!\w)({'|'.join(sorted(_NAMED_NUMBERS, key=len, reverse=True))})(\s+عشرة)?\s+(?={_UNIT})", re.IGNORECASE)
SCORE_BOX = re.compile(r"(?:_{2,}|\.{3,}|…+|[(\[]\s*|\s{2,})\s*/\s*(\d+(?:\.\d+)?)\s*[)\]]?\s*$", re.MULTILINE)  # "____/5", "(  /5)"
_SPLIT = r"[ \t)(\[\]/|\-]*"
SAID_TWICE = re.compile(rf"(\d+(?:\.\d+)?)(\s*{_UNIT}){_SPLIT}(?<!\d)\1\s*{_UNIT}", re.IGNORECASE | re.MULTILINE)  # "5 marks / 5 درجات"
_ANY = r"(?:question|item|statement|point|one|part|answer|سؤال|فقرة|عبارة|اجابة|بند)"
EACH = re.compile(rf"(\d+(?:\.\d+)?)\s*(?:marks?|points?|pts?|درج(?:ة|ه|ات)|علام(?:ة|ات))\s*(?:(?:for|per)\s+)?(?:each|per\s+{_ANY}|لكل\s+{_ANY})"
                  rf"|(?:each\s+{_ANY}|لكل\s+{_ANY})\s*(?:is|has|carries|=|:|is worth)?\s*(\d+(?:\.\d+)?)\s*(?:marks?|points?|درج|علام)", re.IGNORECASE)  # fmt: skip
SECTION = re.compile(r"\s*(?:section|part|القسم|الجزء)\s+\w+", re.IGNORECASE)
CHOICE = "Students may leave out some questions of this paper. Type the marks that count beside its assessment."
_COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "سؤال": 1, "سؤالين": 2,
          "ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9, "عشر": 10}  # fmt: skip
SOME = re.compile(
    r"\b(?P<verb>answer|attempt|solve|choose)\s+(?P<any>any\s+|only\s+)?(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b(?:\s*\(\d+\))?"
    r"(?P<noun>\s+(?:(?:full|complete|essay|other)\s+)?(?:questions?|problems?)\b|(?=\s+(?:out\s+)?(?:of|from)\s+(?:the\s+)?(?:following\s+)?(?:\w+\s+)?(?:questions|problems)\b))?(?P<of>\s+(?:only|(?:out\s+)?of|from)\b)?"
    r"|(?<!\w)(?P<verb2>اجب|اجيبي|اجيبوا|جاوب|حل|اختر|اختاري)\s+(?:(?:عن|على|علي)\s+)?(?P<any2>اي\s+)?"
    r"(?:(?P<n2>\d+|(?:ثلاث|اربع|خمس|ست|سبع|ثمان|ثماني|تسع|عشر)ه?)(?P<noun2>\s+اسئله|(?=\s+من\s+(?:هذه\s+)?الاسئله))?|(?P<few>سؤالين|سؤال)(?:\s+واحد)?)(?!\w)(?P<of2>\s+(?:فقط|من)(?!\w))?",
    re.IGNORECASE,
)


def _lets_choose(text: str, questions: int, inside: bool) -> bool:
    """The paper asks for some of its questions. inside: a line between the questions, where the words must be plainer."""
    folded = re.sub(r"[\u064b-\u0652\u0640]", "", text.translate(DIGITS)).translate(str.maketrans("أإآة", "اااه"))
    for m in SOME.finditer(folded):
        said = (m["n"] or m["n2"] or m["few"]).lower().removesuffix("ه")
        noun = any(m[g] is not None for g in ("noun", "noun2", "few"))
        some = m["any"] or m["any2"] or m["of"] or m["of2"]
        if not noun and (inside or (m["verb"] or m["verb2"]).lower() in ("choose", "اختر", "اختاري")):
            continue  # "Choose one of the following answers" is said of every question
        if some or noun and not inside and (int(said) if said.isdigit() else _COUNT[said]) < questions:
            return True
    return False


LEAD = re.compile(rf"^\s*[(\[]\s*\d+(?:\.\d+)?\s*{_UNIT}\s*[)\]]\s*", re.IGNORECASE)  # "(6 marks) Q1. ..."
MARK_WORDS = re.compile(r"(?<=[(\[])\s*(?:(درجت[اي]ن|علامت[اي]ن)|(?:درجة|علامة)\s+واحدة)\s*(?=[)\]])")  # "(درجتان)"
MARKED_CLO = re.compile(r"(?:CLOs?|مخرج|ناتج)(?:\s*التعلم)?\s*[:#_\-]?\s*((?:\d+\.\d+[\s,،&]*)+)", re.IGNORECASE)
QUESTION_HEAD = re.compile(r"question|السؤال|الأسئلة", re.IGNORECASE)
FORM_HEAD = re.compile(r"criteri|task|description|element|component|البند|المعيار|الوصف|المهمة|المهارة|العنصر", re.IGNORECASE)
BARE = re.compile(r"[(\[]\s*(\d+(?:\.\d+)?)\s*[)\]]\s*$", re.MULTILINE)  # "(6)" at the end of a line
PART = re.compile(r"\s*[(\[]?\s*(?:viii|vii|vi|iv|v|iii|ii|i|[a-h]|هـ|[أابجدهو])\s*[).\-\]]\s*(?=\w)", re.IGNORECASE)
EXAM_HEAD = re.compile(r"(?:assessment|exam|test|activity)(?:\s+(?:name|activity))?|(?:اسم\s+)?(?:الاختبار|التقييم|التقويم|النشاط)", re.IGNORECASE)  # which exam each question is in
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
class FoundTopic:
    text: str
    source: str


@dataclass(frozen=True)
class Specification:
    course: dict[str, Found]
    clos: list[FoundClo]
    assessments: list[FoundAssessment]
    topics: list[FoundTopic] = field(default_factory=list)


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


def _hidden(run) -> bool:
    """Text that the instructor does not see on the page: hidden, tiny, or white outside a table, whose headings may be white."""
    how = _child(run, "rPr") if _name(run) == "r" else None
    if how is None:
        return False
    hidden, size, color = (_child(how, n) for n in ("vanish", "sz", "color"))
    white = color is not None and (_value(color, "val") or "").upper() == "FFFFFF"
    return (
        (hidden is not None and _value(hidden, "val") not in ("0", "false"))
        or (size is not None and (_value(size, "val") or "99").isdigit() and int(_value(size, "val") or 99) <= 6)
        or (white and not any(_name(a) == "tc" for a in run.iterancestors()))
    )


def _text(element) -> str:
    out = []
    for c in element:
        name = _name(c)
        if _hidden(c):
            continue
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
    if path.suffix.lower() in BOOKS:
        try:
            return book_as_document(path, _begins_table)
        except TooLarge:
            raise InputError([f"{path.name}: the file is too large."]) from None
        except Exception:  # openpyxl raises many types for damaged files
            raise InputError([f"{path.name}: the file cannot be opened. Save it in Excel as .xlsx and try again."]) from None
    if path.suffix.lower() not in (".docx", ".pdf"):
        raise InputError([f"{path.name}: open the file in Word and save it as .docx."])
    if path.suffix.lower() == ".pdf":
        from .pdf import Unreadable, read_pdf  # only when needed: it takes a while to load

        try:
            return read_pdf(path)
        except Unreadable as e:
            raise InputError([f"{path.name}: {e}. Open the original in Word and choose that."]) from None
        except OSError:
            raise InputError([f"{path.name}: the file cannot be opened."]) from None
    try:
        check_size(path)
        return Document(str(path))
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # python-docx and lxml raise many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as a Word file."]) from None


def _at(path: Path, block, place: str) -> str:
    """Where a block stands. A PDF has pages, and its paragraphs cannot be counted by eye. Excel has sheets and rows."""
    if (sheet := block.get("sheet")) is not None:
        return f"{path.name}, sheet {sheet}, row {block.get('row')}"
    page = block.get("page")
    if page is None:
        return f"{path.name}, {place}"
    return f"{path.name}, page {page}" + ("" if place.startswith("paragraph") else f", {place}")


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


def _row(source: str, r: int) -> str:
    """Row r of the table at source. In Excel the row is that of the sheet."""
    sheet = re.fullmatch(r"(.+, sheet .+, row )(\d+)", source, re.DOTALL)
    return f"{sheet[1]}{int(sheet[2]) + r - 1}" if sheet else f"{source}, row {r}"


def _begins_table(row: list[str]) -> bool:
    """The headings of the outcomes or of the assessments."""
    outcomes = any(OUTCOME_HEAD.search(h) and not PLO_HEAD.search(h) for h in row) and any(PLO_HEAD.search(h) for h in row)
    shares = [h for h in row if PERCENT_HEAD.search(h) and len(h) < 60 and not re.search(r"\d", h)]
    return outcomes or _topic_columns(row) is not None or bool(shares) and any(ACTIVITY_HEAD.search(h) and h not in shares for h in row)


def _topic_columns(row: list[str]) -> int | None:
    """Where the topics stand, in a row of headings that also has their hours or weeks."""
    at = next((i for i, h in enumerate(row) if TOPIC_HEAD.fullmatch(_clean(h).rstrip(" :"))), None)
    return at if at is not None and any(HOUR_HEAD.search(h) and len(h) < 60 for h in row) else None


def _title(text: str) -> str:
    """The name of a topic without the details under it. A name that a narrow column broke goes on in small letters, or after a comma or "and"."""
    first, *rest = [_clean(line) for line in text.split("\n") if line.strip()] or [""]
    for line in rest:
        if not (line[0].islower() or re.search(r"(?:[,&،]|\b(?:and|or|of|the|to|in))$", first)):
            break
        first += f" {line}"
    return first


def _topic_rows(rows: list[list[str]], source: str) -> list[FoundTopic]:
    for n, head in enumerate(rows[:3]):
        if (at := _topic_columns(head)) is not None:
            break
    else:
        return []
    return [
        FoundTopic(_title(row[at]), _row(source, r))
        for r, row in enumerate(rows[n + 1 :], n + 2)
        if len(row) > at and re.search(r"[^\W\d_]", row[at]) and not any(TOTAL_ROW.fullmatch(_clean(c).rstrip(" :")) for c in row)
    ]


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
        out.append(FoundClo(code, DOMAINS.get(code[:1], ""), text, _clean(row[plo]), _row(source, r),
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
            out.append(FoundAssessment(name, _amount(row[share[0]]), _row(source, r)))
    return out


def read_specification(path: Path, doc=None) -> Specification:
    """doc: the file, when it is already open."""
    path = Path(path)
    course: dict[str, Found] = {}
    clos: list[FoundClo] = []
    assessments: list[FoundAssessment] = []
    topics: list[FoundTopic] = []

    def keep(field: str, value: str, source: str) -> None:
        value = _clean(value).rstrip(".")
        if value and not UNFILLED.match(value):
            course.setdefault(field, Found(value, source))

    paragraphs = tables = 0
    for kind, block in _blocks((doc or _open(path)).element.body):
        if kind == "p":
            paragraphs += 1
            for label, value in _identity(_text(block)):
                keep(label, value, _at(path, block, f"paragraph {paragraphs}"))
            continue
        tables += 1
        source, rows = _at(path, block, f"table {tables}"), _rows(block)
        clos = clos or _clo_rows(rows, source)
        assessments = assessments or _assessment_rows(rows, source)
        topics = topics or _topic_rows(rows, source)
        for r, row in enumerate(rows, 1):
            for i, cell in enumerate(row):
                label = LABELS.get(cell.strip().rstrip(":").strip().lower())
                if label and i + 1 < len(row) and row[i + 1].strip().rstrip(":").strip().lower() not in LABELS:
                    keep(label, row[i + 1], _row(source, r))
                for name, value in _identity(cell):
                    keep(name, value, _row(source, r))
    return Specification(course, clos, assessments, topics)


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
    text = re.sub(r"(\d*)([¼½¾])", lambda m: f"{m[1] or 0}{HALVES[m[2]]}", text).translate(DIGITS)
    text = re.sub(r"(?<!\w)نصف درجة", "0.5 درجة", re.sub(r"(?<!\w)درجة ونصف", "1.5 درجة", text))
    text = re.sub(rf"(?<=[(\[])\s*درجة(?=\s+لكل\s+{_ANY})", "1 درجة", text)
    text = re.sub(r"(?<=[(\[])\s*(\d+)\s*M\s*(?=[)\]])", r"\1 marks", text)  # "(5M)", but "(5 m)" is a length
    text = re.sub(rf"[(\[]\s*(\d+(?:\.\d+)?)\s*[)\]]\s*(?={_UNIT})", r"\1 ", text)  # "(5) marks"
    text = NUMBER_WORDS.sub(lambda m: f"{_NAMED_NUMBERS[m[1].lower()] + (10 if m[2] else 0)} ", text)
    text = MARK_WORDS.sub(lambda m: f"{2 if m[1] else 1} درجة", text)
    return SAID_TWICE.sub(r"\1\2", SCORE_BOX.sub(r" (\1 marks)", text))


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
              marks: str | None = None, codes: str = "", note: str = "", each: str | None = None, items: int = 0) -> Question:  # fmt: skip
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
        apiece = EACH.search(latin)
        if apiece and items:
            value = _plain(f"{items * float(apiece[1] or apiece[2]):g}")
            notes.append(f"Counted {items} parts of {apiece[1] or apiece[2]} marks each. Compare with the paper.")
        elif apiece:
            value = None
            notes.append("No marks found.")
        elif each and not every:
            value = _plain(each)
        elif value is None:
            notes.append(f"Several marks found: {', '.join(every)}." if every else "No marks found.")
        elif len(first) == 1 and len(every) > 1:
            notes.append(f"Several marks found: {', '.join(every)}.")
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
    if not 2 <= len(parts) <= 26 or any(len(m) != 1 for m in marks) or (whole and [_plain(x) for x in whole] != [sum(_plain(m[0]) for m in marks)]):
        only = _marks(lines[:1], True) or _marks(lines, True)
        return [{**q, "marks": only[0]} if bare and not _marks(lines, False) and len(only) == 1 else q]
    return [{**q, "label": f"{q['label']}{ascii_lowercase[n]}", "lines": [*shared, *part], "marks": m[0], "note": q["note"] if not n else "", "each": None}
            for n, (part, m) in enumerate(zip(parts, marks, strict=True))]  # fmt: skip


def _shown_text(run) -> bool:
    return any(_name(c) == "t" and (c.text or "").strip() for c in run)


def _unread(block) -> str:
    names = {_name(e) for e in block.iter()}
    kinds = [w for w, tags in (("an equation", {"oMath"}), ("a picture", {"drawing", "pict", "object"})) if names & tags]
    if any(_hidden(e) and _shown_text(e) for e in block.iter()):
        kinds.append("hidden text")
    return " and ".join(kinds)


def _total(text: str) -> int | float | None:
    """The marks in a line such as "Total: 30 marks"."""
    text = _digits(text)
    if re.match(r"total\s*[-+*/]?=|\w+\s*[-+*/]?=\s*[^\W\d]", text.strip()):  # a line of code: total = total / 2
        return None
    return _amount(text) if TOTAL_ROW.match(text.strip()) and len(text) < 60 else None


def repeated(questions: list[Question]) -> list[Question]:
    """The same words asked twice, as in two versions of one exam, would count twice."""
    seen: dict[str, str] = {}
    out = []
    for q in questions:
        words = " ".join(key_words(MARKS.sub("", _digits(re.sub(NAMED, "", _digits(q.text), count=1)))))
        if len(words.split()) >= 4 and words in seen:
            q = replace(q, note=f"The same text is in {seen[words]}. {q.note}".strip())
        seen.setdefault(words, q.source)
        out.append(q)
    return out


def _cover(rows: list[list[str]]) -> dict[str, int | float]:
    """The marks of each question from the table on the cover, which names the questions but does not ask them."""

    def label(cell: str) -> str:
        cell = cell.translate(DIGITS).strip().rstrip(".):")
        number = NAMED.fullmatch(cell) or PLAIN.fullmatch(cell) or re.fullmatch(r"(\d{1,2})", cell)
        return _label(number)[0] if number and number.re is NAMED else f"Q{number[1]}" if number else ""

    for table in (rows, [list(r) for r in zip(*rows, strict=False)]):  # the questions stand in a column or in a row
        if not table or not QUESTION_HEAD.search(table[0][0]) and not NAMED.match(table[0][0]):
            continue
        body = [r for r in table[1:] if r[0].strip() and not TOTAL_ROW.match(r[0].strip())]
        if not body or not all(label(r[0]) for r in body):
            continue
        for i, head in enumerate(table[0]):
            if i and MARK_HEAD.search(head) and all(i < len(r) and _amount(r[i]) is not None for r in body):
                return {label(r[0]): _amount(r[i]) for r in body}
    return {}


def _asked_in(row: list[str]):
    """The number of a question that has a table row, or a whole table, of its own."""
    number = NAMED.match(row[0].translate(DIGITS)) if row else None
    rest = " ".join(c for i, c in enumerate(row) if i == 0 or c != row[i - 1])[number.end() :] if number else ""
    return number if len(re.findall(r"[^\W\d_]{2,}", MARKS.sub("", _digits(rest)))) > 2 else None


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


def read_questions(path: Path, assessments: list[str], codes: list[str], doc=None) -> list[Question]:
    """Every question of a paper in order. Text after a question's first line belongs to it until the next one."""
    path = Path(path)
    doc = doc or _open(path)
    blocks = list(_blocks(doc.element.body))
    texts = [LEAD.sub("", _digits(_text(b)), count=1) if kind == "p" else "" for kind, b in blocks]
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
    covers: dict[tuple[str, str], int | float] = {}
    each: str | None = None  # "(2 marks each)" above a group of questions
    totals: list[tuple[int, int | float]] = []  # the paper says so after this many questions
    first, asked_for = next((n for n, s in enumerate(starts) if s), len(texts)), sum(map(bool, starts))
    said = [t if kind == "p" else " ".join(c for row in _rows(b) for c in row) if n < first < len(texts) else "" for n, ((kind, b), t) in enumerate(zip(blocks, texts, strict=True))]
    choice = any(_lets_choose(t, asked_for, inside=n >= first) for n, t in enumerate(said) if not (n >= first and starts[n]))

    def close() -> None:
        nonlocal current
        if current:
            current["unread"] = " and ".join(sorted(current["unread"]))
            out.append(current)
        current = None

    for at, ((kind, block), start) in enumerate(zip(blocks, starts, strict=True)):
        if kind == "p":
            paragraphs += 1
            text = _text(block)
            if not start:
                apiece = EACH.search(_digits(text))
                following = next((n for n in range(at + 1, len(blocks)) if blocks[n][0] == "tbl" or texts[n].strip()), None)
                if len(text) < 150 and following is not None and starts[following] and (apiece or SECTION.match(text)):
                    close()  # a title above a group of questions
                    each, automatic, last = (apiece[1] or apiece[2]) if apiece else None, 0, 0
                    continue
                heading = _style(block, doc).lower().startswith(("heading", "title"))
                title = _assessment_in(text, assessments) if heading or (not out and not current and not from_name) else ""
                if not title and not from_name and len(text) < 80:
                    named = _assessment_in(text, assessments)
                    title = named if _is_title(text, named) else ""
                if not title and not from_name and len(text) < 150 and following is not None:  # "Midterm exam: 25%, 50 marks, week 7"
                    below, body = blocks[following]
                    if starts[following] or below == "tbl" and _question_table(_rows(body), form=False):
                        lead = re.split(r"\s*(?:[:(،,|]|\s[-–—]\s)", text, maxsplit=1)[0]
                        named = _assessment_in(lead, assessments) if lead != text else ""
                        title = named if _is_title(lead, named) else ""
                        heading = heading or bool(title)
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
                           "source": _at(path, block, f"paragraph {paragraphs}"), "note": missed, "each": each, "items": 0}  # fmt: skip
            if (total := _total(text)) is not None:
                totals.append((len(out) + bool(current), total))
            if current:
                current["lines"].append(text)
                current["items"] += bool(not start and (PLAIN.match(texts[at]) or lists[at]))
                current["unread"] |= {_unread(block)} - {""}
            continue
        tables += 1
        rows = _rows(block)
        if on_cover := _cover(rows):
            covers |= {(section, label): marks for label, marks in on_cover.items()}
            continue
        columns = _question_table(rows, form=current is None)
        if columns is None:
            if rows and all(_asked_in(row) for row in rows[:1]):
                for r, row in enumerate(rows, 1):
                    if number := _asked_in(row):
                        close()
                        label, last = _label(number)
                        current = {"label": label, "assessment": section, "lines": [], "unread": set(),
                                   "source": _at(path, block, f"table {tables}, row {r}"), "note": "", "each": each, "items": 0}  # fmt: skip
                    current["lines"].append(" ".join(c for i, c in enumerate(row) if i == 0 or c != row[i - 1]))
                current["unread"] |= {_unread(block)} - {""}
                continue
            if current:
                current["lines"] += [" | ".join(row) for row in rows]
                current["items"] += sum(any(len(c.split()) > 2 for c in row) for row in rows)
                current["unread"] |= {_unread(block)} - {""}
            continue
        at, marks, label, clo = columns
        exam = next((i for i, h in enumerate(rows[0]) if EXAM_HEAD.fullmatch(h.strip()) and i not in (at, marks, clo)), None)
        if exam is not None and label == exam:  # the first column names the exam, and the next one may hold the number
            label = exam + 1 if exam + 1 < at and exam + 1 not in (marks, clo) else None
        asked = [row[at].translate(DIGITS).strip().rstrip(".):") for row in rows[1:] if at < len(row)]
        if all(not x or x.isdigit() or NAMED.fullmatch(x) or TOTAL_ROW.match(x) for x in asked):
            continue  # the cover's table of marks: it names the questions but does not ask them
        close()
        for r, (row, tr) in enumerate(zip(rows[1:], list(_inside(block, "tr"))[1:], strict=True), 2):
            if any(TOTAL_ROW.match(c.strip()) for c in row) and len(row) > marks and _amount(row[marks]) is not None:
                totals.append((len(out), _amount(row[marks])))
            if len(row) < len(rows[0]) or not row[at].strip() or any(TOTAL_ROW.match(c.strip()) for c in row):
                continue
            name = _clean(row[label]).translate(LATIN) if label is not None else str(r - 1)
            number = NAMED.fullmatch(name.translate(DIGITS).rstrip(".):")) or re.fullmatch(r"(\d+)", name.rstrip(".):"))
            if number:
                name = _label(number)[0]
            of = section if exam is None else _assessment_in(row[exam], assessments)
            out.append(_question(name, of, [row[at]], _at(path, tr, f"table {tables}, row {r}"), codes, _unread(tr),
                                 row[marks], row[clo] if clo is not None else ""))  # fmt: skip
    close()
    if not out:
        raise InputError([f"{path.name}: no questions were found. Start each one with a number, such as Q1 or السؤال الأول."])
    unmarked = [q["lines"] for q in out if isinstance(q, dict) and not _marks(q["lines"], False)]
    bare = all(_marks(lines, True) for lines in unmarked)  # one without a number, and "(2)" may be an equation
    found = [x for q in out for x in ([_question(known=codes, **p) for p in _parts(q, bare)] if isinstance(q, dict) else [q])]
    if not choice:
        sizes = [len(_parts(q, bare)) if isinstance(q, dict) else 1 for q in out]
        for asked, total in totals:
            end = sum(sizes[:asked])
            own = [q.marks for q in found[:end]]
            same = [q.marks for q in found[:end] if q.assessment == found[end - 1].assessment] if end else []
            sums = {round(sum(x), 6) for x in (own, same, own[end - sizes[asked - 1] :]) if x and None not in x} if end else set()
            if sums and total not in sums and None not in own:
                note = f"The paper's total is {total} marks, but its questions add up to {_plain(f'{sum(same):g}')}."
                found[end - 1] = replace(found[end - 1], note=f"{note} {found[end - 1].note}".strip())
    for (paper, label), marks in covers.items():
        own = [n for n, q in enumerate(found) if q.assessment == paper and re.fullmatch(rf"{label}[a-z]?", q.label)]
        if len(own) == 1 and found[own[0]].marks is None and "No marks found." in found[own[0]].note:
            found[own[0]] = replace(found[own[0]], marks=marks, note=found[own[0]].note.replace("No marks found.", "").strip())
        elif own and all(found[n].marks is not None for n in own) and round(sum(found[n].marks for n in own), 6) != marks:
            found[own[0]] = replace(found[own[0]], note=f"The cover gives this question {marks} marks. {found[own[0]].note}".strip())
    if choice:
        known = {total for _, total in totals}
        note = f"{CHOICE} The paper's total is {known.pop()} marks." if len(known) == 1 else CHOICE
        found = [replace(q, note=f"{note} {q.note}".strip()) for q in found]
    return found
