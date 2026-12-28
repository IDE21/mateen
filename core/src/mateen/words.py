"""The words of a grade file, in English and in Arabic. Either is read everywhere; Mateen writes one or the other."""

import re

from .model import ABSENT, EXCUSED, NOT_CHOSEN, STATUSES

SHEETS = ("Grades", "درجات متين")  # not a bare "الدرجات": instructors call their own sheets that
GUIDES = ("Guide", "الشرح")
HEADS = {"student_key": "رمز الطالب", "status": "الحالة", "student_id": "الرقم الجامعي", "name": "الاسم"}
STATES = {
    "active": "active", "withdrawn": "withdrawn", "denied": "denied", "in progress": "in progress", "incomplete": "incomplete",
    "نشط": "active", "منتظم": "active", "منسحب": "withdrawn", "منسحبه": "withdrawn", "محروم": "denied", "محرومه": "denied", "مستمر": "in progress", "غير مكتمل": "incomplete",
}  # fmt: skip
AWAY = {"absent": ABSENT, "غائب": ABSENT, "غائبه": ABSENT, "غ": ABSENT, "excused": EXCUSED, "معذور": EXCUSED, "معذوره": EXCUSED,
        "not chosen": NOT_CHOSEN, "لم يختر": NOT_CHOSEN, "لم تختر": NOT_CHOSEN, "متروك": NOT_CHOSEN}  # fmt: skip
AR_STATUSES = dict(zip(STATUSES, ("نشط", "منسحب", "محروم", "مستمر", "غير مكتمل"), strict=True))
AR_AWAY = {ABSENT: "غائب", EXCUSED: "معذور", NOT_CHOSEN: "لم يختر"}


def same(text) -> str:
    """One spelling for headings: case, spaces, hamza, ta marbuta and alef maqsura do not matter."""
    text = re.sub(r"[\u064b-\u0652\u0640]", "", str(text)).lower()
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return " ".join(re.sub(r"[.:_]", " ", text).split())


def state(value) -> str | None:
    """The status in a cell; empty is active, and a word Mateen does not know is None."""
    return "active" if value is None or not str(value).strip() else STATES.get(same(value))


def away(value) -> str | None:
    return AWAY.get(same(value)) if isinstance(value, str) else None


def marks_sheet(names) -> str | None:
    """The sheet of marks in a grade file of Mateen's."""
    return next((s for s in SHEETS if s in names), None)
