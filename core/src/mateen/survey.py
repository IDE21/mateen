"""Read the student survey and count it. Who answered is never kept: no name, number, address or time.

What the students wrote in their own words is shown to the instructor alone, in no order of theirs. The summary does not have it.
"""

import datetime
import re
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .cli import FEW
from .intake import LATIN, _clean
from .model import InputError
from .office import BOOKS
from .report import is_arabic, percent
from .roster import IDS, NAMES, _among, _book, _same, _whole

HEADING_ROWS = 15  # titles may stand above the answers
LONGEST, MOST = 200, 80  # letters of a question, and questions
AWAY = {"n/a", "na", "not applicable", "لا ينطبق", "غير منطبق", "-"}
# The words of each scale, from the best. The words for the same answer stand together.
SCALES = {
    "yes": (("yes", "نعم"), ("partly", "somewhat", "maybe", "to some extent", "الي حد ما", "ربما", "احيانا"), ("no", "لا")),
    "agree": (
        ("strongly agree", "totally agree", "اوافق بشده", "موافق بشده", "موافقه بشده", "اوافق تماما", "موافق تماما", "موافقه تماما"),
        ("agree", "اوافق", "موافق", "موافقه"),
        ("neutral", "neither agree nor disagree", "undecided", "not sure", "محايد", "محايده", "غير متاكد", "غير متاكده"),
        ("disagree", "لا اوافق", "غير موافق", "غير موافقه"),
        ("strongly disagree", "totally disagree", "لا اوافق بشده", "غير موافق بشده", "غير موافقه بشده", "لا اوافق اطلاقا", "لا اوافق تماما", "غير موافق اطلاقا"),
    ),
    "quality": (("excellent", "ممتاز", "ممتازه"), ("very good", "جيد جدا", "جيده جدا"), ("good", "جيد", "جيده"), ("fair", "acceptable", "مقبول", "مقبوله"), ("poor", "weak", "ضعيف", "ضعيفه")),
    "satisfied": (
        ("very satisfied", "راض جدا", "راضي جدا", "راضيه جدا"), ("satisfied", "راض", "راضي", "راضيه"), ("neutral", "محايد", "محايده"),
        ("dissatisfied", "unsatisfied", "غير راض", "غير راضي", "غير راضيه"), ("very dissatisfied", "very unsatisfied", "غير راض جدا", "غير راضي جدا", "غير راضيه جدا", "غير راض اطلاقا"),
    ),
    "often": (("always", "دائما"), ("often", "usually", "غالبا"), ("sometimes", "احيانا"), ("rarely", "نادرا"), ("never", "ابدا", "مطلقا")),
}  # fmt: skip
POINTS = {
    scale: {w.replace(" ", ""): (3 if scale == "yes" else 5) - n for n, words in enumerate(levels) for w in words} for scale, levels in SCALES.items()
}
FULL = {"agree": {1, 5}, "satisfied": {1, 5}, "quality": {2, 4}, "often": {2, 4}}  # one of these shows a scale of five, and not a shorter one
GOOD = {  # the two best answers together, or the yes
    "en": {"yes": "{} yes", "agree": "{} agree", "quality": "{} excellent or very good", "satisfied": "{} satisfied", "often": "{} always or often"},
    "ar": {"yes": "نسبة نعم {}", "agree": "نسبة الموافقين {}", "quality": "نسبة ممتاز وجيد جدًا {}", "satisfied": "نسبة الراضين {}", "often": "نسبة دائمًا وغالبًا {}"},
}
WORDS = {
    "en": {"people": "Student survey: {} students answered.", "title": "Student survey:", "mean": "Average of the questions: {}.", "of": "{} of {}", "and": ", ",
           "some": " ({} answers)", "few": "fewer than {} answers, so its result is not given"},
    "ar": {"people": "استبيان الطلاب: عدد من جاوبوا {}.", "title": "استبيان الطلاب:", "mean": "متوسط العبارات: {}.", "of": "{} من {}", "and": "، ",
           "some": " (عدد الإجابات {})", "few": "أقل من {} إجابات، فلا تُذكر نتيجتها"},
}  # fmt: skip
WHEN = re.compile(r"timestamp|(?:start|completion|last modified) time|submitted (?:on|at)|طابع زمني|(?:وقت|تاريخ) (?:البدء|الاكمال|الانتهاء|الارسال|التقديم)")
# Headings that are about the student or the row. A question can hold the same words, so these count in a short heading only.
ABOUT = {
    "no", "id", "م", "ت", "رقم", "الرقم", "تسلسل", "التسلسل", "section", "شعبه", "الشعبه", "level", "المستوي", "gpa", "المعدل", "age", "العمر", "السن", "gender", "الجنس",
    "semester", "الفصل", "year", "السنه", "time", "date", "الوقت", "التاريخ", "points", "score", "النقاط", "الدرجه", "total", "المجموع",
}  # fmt: skip
WHO = re.compile(r"\b(?:name|e-?mail|phone|mobile|username|user|الاسم|اسم|اسمك|اسمكم|البريد|بريدك|الايميل|ايميلك|الجوال|جوالك|الهاتف|رقمك|الرقم الجامعي|رقم الطالب)\b")
MEAN = re.compile(r"(?:the )?(?:mean|average|avg)(?: score)?|(?:المتوسط|متوسط)(?: (?:الحسابي|العباره|الدرجه|التقييم))?")
OUT_OF = re.compile(r"\(?\s*(?:out of|of|من)\s*(\d{1,2})\s*\)?\s*$")
ALL_OF_THEM = re.compile(r"(?:overall|total|general|grand)\b.*|(?:المتوسط|المعدل|التقييم) (?:العام|الكلي)|المجموع|الاجمالي|الكلي")
SURVEY = re.compile(r"\b(?:survey|questionnaire)\b|استبيان|استبانه|استطلاع")
NOTHING = {"no", "none", "nothing", "no comment", "no comments", "n/a", "لا", "لا يوجد", "لايوجد", "لا شي", "لا شيء", "ما عندي"}


class TooFew(InputError):
    """So few answers that a result would tell what one student said."""


@dataclass(frozen=True)
class Line:
    """One question, and what was answered. The answers have no order that leads to a student."""

    text: str
    kind: str  # a scale of words, numbers, mean or percent
    values: tuple[Fraction, ...]


@dataclass(frozen=True)
class Survey:
    lines: tuple[Line, ...]
    comments: tuple[str, ...] = ()
    people: int | None = None  # None: the file is a summary and does not say
    scale: int | None = None  # the best answer in numbers, as far as the file shows it
    asks: bool = False  # the instructor must say what the best number is
    overall: Fraction | None = None  # as a summary gives it


# --- Reading


def _values(ws) -> list[list]:
    """The cells as they are shown, where that matters: 0.87 in a percentage cell is 87%."""
    rows = []
    for cells in ws.iter_rows():
        rows.append([f"{round(c.value * 100, 6):g}%" if "%" in (c.number_format or "") and _rate(c.value) is not None else c.value for c in cells])
    return rows


def _empty(value) -> bool:
    return value is None or (isinstance(value, str) and (not value.strip() or _among(value, AWAY)))


def _rate(value) -> Fraction | None:
    """A plain number, also when it was written as a text."""
    if isinstance(value, bool) or isinstance(value, (datetime.date, datetime.time)):
        return None
    text = str(value).translate(LATIN).strip()
    return Fraction(text) if re.fullmatch(r"\d{1,3}(?:\.\d+)?", text) else None


def _word(value, scale: str) -> int | None:
    """The points of an answer. "5 - Strongly agree" is known by its words."""
    if not isinstance(value, str):
        return None
    text = re.sub(r"^\s*[(\[]?\d+[)\]]?\s*[-–:.=]?\s*|\s*[-–:=(\[]+\s*\d+\s*[)\]]?\s*$", "", value.translate(LATIN))
    return POINTS[scale].get(_whole(text).strip("!،,"))


def _question(heading) -> str:
    """The words of the question alone, without its number, or the title of the grid it stands in."""
    text = _clean(str(heading or ""))
    if inner := re.fullmatch(r".{2,}\[(.+)\]", text):
        text = inner[1]
    return re.sub(r"^(?:Q|س)?\s*\d+\s*[-–.):]\s*", "", text, flags=re.IGNORECASE).rstrip(" :.*")[:LONGEST]


def _about(heading) -> bool:
    """Whether a heading asks who or when, and not what the student thinks."""
    said = _same(heading or "")
    words = said.split()
    return not re.search(r"[^\W\d_]", said) or _among(said, NAMES | IDS) or bool(WHEN.search(said)) or len(words) <= 2 and bool(ABOUT & set(words))


def _column(heading, answers: list) -> Line | None:
    """A question that was answered on a scale."""
    given = [a for a in answers if not _empty(a)]
    if _about(heading) or not given:
        return None
    for scale in SCALES:
        if None not in (points := [_word(a, scale) for a in given]):
            return Line(_question(heading), scale, tuple(sorted(map(Fraction, points))))
    if len(given) >= 3 and None not in (rates := [_rate(a) for a in given]) and max(rates) <= 10:
        return Line(_question(heading), "numbers", tuple(sorted(rates)))
    return None


def _answers(sheets: list[list[list]], pages: bool) -> tuple[list, dict[int, Line], list[list]]:
    """The headings, the questions by column and the rows of the sheet with the most questions."""
    best: tuple[list, dict[int, Line], list[list]] = [], {}, []
    for s, rows in enumerate(sheets):
        for n, heads in enumerate(rows[:HEADING_ROWS]):
            if sum(not _empty(h) for h in heads) < 1 or not any(isinstance(h, str) for h in heads):
                continue
            under = [r for r in rows[n + 1 :] if any(not _empty(c) for c in r)]
            if pages:  # of Word or PDF: each page may have a table of its own
                under += [r for more in sheets[s + 1 :] if more and len(more[0]) == len(heads) for r in more if r != heads]
            found = {i: line for i, h in enumerate(heads) if (line := _column(h, [r[i] for r in under if i < len(r)]))}
            if len(found) > len(best[1]):
                best = heads, found, under
    return best


def _means(sheets: list[list[list]]) -> tuple[list[Line], Fraction | None, int | None, bool]:
    """A summary made elsewhere: statements with the average of each. Also its overall average, its scale, and whether it is about opinions."""
    lines, overall, scale, options = [], None, None, False
    for rows in sheets:
        at = text = None
        for row in rows:
            heads = [_same(c) if isinstance(c, str) else "" for c in row]
            mean = next((i for i, h in enumerate(heads) if MEAN.fullmatch(OUT_OF.sub("", h).strip())), None)
            if mean is not None and sum(map(bool, heads)) >= 2:
                at, text = mean, next((i for i, h in enumerate(heads) if h and i != mean and not _about(h)), None)
                if top := OUT_OF.search(heads[mean]):
                    scale = int(top[1])
                options |= sum(any(_word(h, s) for s in SCALES if s != "yes") for h in heads) >= 3
                continue
            if at is None or text is None or max(at, text) >= len(row) or not isinstance(row[text], str) or not re.search(r"[^\W\d_]", row[text]):
                continue
            share = re.fullmatch(r"(\d{1,3}(?:\.\d+)?)\s*%", str(row[at] or "").translate(LATIN).strip())
            value = Fraction(share[1]) / 100 if share else _rate(row[at])
            if value is None or value > (1 if share else 10):
                continue
            if ALL_OF_THEM.fullmatch(_same(row[text])):
                overall = value
            else:
                lines.append(Line(_question(row[text]), "percent" if share else "mean", (value,)))
    if len({x.kind for x in lines}) > 1:
        return [], None, None, False
    return lines, overall, scale, options


def _comments(heads: list, rows: list[list], rated: dict[int, Line]) -> tuple[str, ...]:
    """What was written freely. In the order of the letters, so that no row leads to a student."""
    found = []
    for i, head in enumerate(heads):
        if i in rated or _about(head) or WHO.search(_same(head)):
            continue
        said = [_clean(r[i]) for r in rows if i < len(r) and isinstance(r[i], str) and r[i].strip()]
        if len(set(said)) * 3 > len(said):  # not a choice among a few
            found += [t for t in said if _same(t).strip("-!، ") not in NOTHING and re.search(r"[^\W\d_]", t)]
    return tuple(sorted(found))


def is_survey(wb, words: str = "") -> bool:
    """Among the files of a course: only when nothing else looks like it. words: the text around the tables."""
    sheets = [_values(ws) for ws in wb.worksheets]
    heads, found, _ = _answers(sheets, False)
    opinions = [x for x in found.values() if x.kind not in ("numbers", "yes") and len(x.values) >= 3]
    if len(opinions) >= 2 or len(found) >= 2 and any(WHEN.search(_same(h or "")) for h in heads):
        return True
    lines, _, _, options = _means(sheets)
    around = " ".join([words, *(str(c) for rows in sheets for r in rows[:3] for c in r if isinstance(c, str))])
    return len(lines) >= 3 and (options or bool(SURVEY.search(_same(around))))


def read_survey(path: Path) -> Survey:
    path = Path(path)
    book = _book(path)
    sheets = [_values(ws) for ws in book.worksheets if ws.sheet_state == "visible"]
    heads, found, rows = _answers(sheets, path.suffix.lower() not in BOOKS)
    means, overall, scale, _ = _means(sheets)
    if len(means) > len(found):
        if means[0].kind == "percent":
            return Survey(tuple(means[:MOST]), overall=overall)
        return Survey(tuple(means[:MOST]), scale=scale, asks=True, overall=overall)
    if not found:
        raise InputError([f"{path.name}: no answers of a survey were found. It needs a column for each question, or the average of each."])
    people = sum(any(i < len(r) and not _empty(r[i]) for i in found) for r in rows)
    if people < FEW:
        raise TooFew([f"{path.name}: fewer than {FEW} students answered, so a result would show what one of them said."])
    lines = [line for _, line in sorted(found.items())][:MOST]
    top = max((max(x.values) for x in lines if x.kind == "numbers"), default=None)
    guess = 5 if top is None or top == 5 else 10 if top > 7 else None
    return Survey(tuple(lines), _comments(heads, rows, found), people, guess, top is not None)


# --- Telling


def _plain(value: Fraction) -> str:
    """Two decimals, halves rounded up."""
    n = int(value * 100 + Fraction(1, 2))
    return f"{n // 100}.{n % 100:02d}"


def summary(survey: Survey, scale: int | None = None, turned: bool = False, picked: Sequence[int] | None = None) -> str:
    """The text for the report, in the language of the questions.

    scale: the best answer in numbers. turned: one is the best. picked: which questions, by their place. ValueError: "scale" or "none".
    """
    lines = [x for n, x in enumerate(survey.lines) if picked is None or n in picked]
    if not lines:
        raise ValueError("none")
    numbers = [v for x in lines if x.kind in ("numbers", "mean") for v in x.values]
    if numbers and (scale is None or scale < 2 or max(numbers) > scale):
        raise ValueError("scale")
    tongue = "ar" if sum(is_arabic(x.text) for x in lines) * 2 > len(lines) else "en"
    words, seen = WORDS[tongue], {s: {int(v) for x in survey.lines if x.kind == s for v in x.values} for s in FULL}
    low = 0 if numbers and min(numbers) == 0 else 1
    told, means = [], []
    for n, x in enumerate(lines, 1):
        count, parts = len(x.values), []
        if survey.people is not None and count < FEW:
            told.append(f"{n}. {x.text}: {words['few'].format(FEW)}.")
            continue
        mean, top = sum(x.values) / count, 5 if x.kind in FULL and seen[x.kind] & FULL[x.kind] else None
        if x.kind in ("numbers", "mean"):
            mean, top = scale + low - mean if turned else mean, scale
        if x.kind == "percent":
            parts.append(percent(mean, ""))
            means.append((mean, None))
        if top:
            parts.append(words["of"].format(_plain(mean), top))
            means.append((mean, top))
        if x.kind in SCALES:
            best = {3} if x.kind == "yes" else {4, 5}
            parts.append(GOOD[tongue][x.kind].format(percent(Fraction(sum(v in best for v in x.values), count), "")))
        some = words["some"].format(count) if survey.people is not None and count < survey.people else ""
        told.append(f"{n}. {x.text}: {words['and'].join(parts)}{some}.")
    out = [words["title"] if survey.people is None else words["people"].format(survey.people)]
    if len(means) > 1 and len({top for _, top in means}) == 1:
        top = means[0][1]
        mean = sum(m for m, _ in means) / len(means)
        if survey.overall is not None and len(lines) == len(survey.lines):  # as the university gives it
            mean = scale + low - survey.overall if turned else survey.overall
        out.append(words["mean"].format(words["of"].format(_plain(mean), top) if top else percent(mean, "")))
    return "\n".join(out + told)
