"""What each file that Mateen makes is called in the window: in the language of the course, by what it is for, the main one first."""

import re

from .form import form_filename
from .model import Course
from .report import is_arabic, report_filename

PLAIN = {"matrix": "matrix.xlsx", "audit": "audit.json"}  # the command line: for scripts, the same for every course
ENGLISH = {
    "form": "Course report TP-154 (draft)", "report": "Mateen's own report (draft)", "matrix": "How each outcome was calculated",
    "audit": "Where each figure came from", "drafts": "Suggestions to review",
}  # fmt: skip
ARABIC = {
    "form": "تقرير المقرر TP-154 (مسودة)", "report": "تقرير متين (مسودة)", "matrix": "حساب تحقق كل مخرج",
    "audit": "مصدر كل رقم", "drafts": "اقتراحات تراجعها",
}  # fmt: skip
ENDS = {"form": ".docx", "report": ".docx", "matrix": ".xlsx", "audit": ".json", "drafts": ".xlsx"}
LONG = 40  # letters of the title: Windows refuses long paths


def in_arabic(course: Course) -> bool:
    return sum(is_arabic(c.text) for c in course.clos) * 2 > len(course.clos)


def _safe(text: str) -> str:
    return " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", text).split())


def output_names(course: Course, form: bool, drafts: bool = False) -> dict[str, str]:
    """The name of each file by its kind, in order. form, drafts: whether there is one."""
    said = ARABIC if in_arabic(course) else ENGLISH
    whose = " - ".join(p for p in (_safe(course.code), _safe(course.section), _safe(course.title)[:LONG].strip()) if p)  # a number just before .docx is shown turned round in Arabic
    kinds = [k for k in ENDS if (k != "form" or form) and (k != "drafts" or drafts)]
    return {k: f"{n} - {said[k]}{f' - {whose}' if k in ('form', 'report') else ''}{ENDS[k]}" for n, k in enumerate(kinds, 1)}


def plain_names(course: Course, form: bool) -> dict[str, str]:
    return ({"form": form_filename(course)} if form else {}) | {"report": report_filename(course)} | PLAIN


def without_number(name: str) -> str:
    """For a folder that has an order of its own."""
    return re.sub(r"^\d+ - ", "", name)
