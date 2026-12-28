"""The course file that a college keeps for each course: one folder, a place in it for each document, and a checklist.

The folder itself is what counts: a file that the instructor puts in by hand is seen, and one that is taken out is missing again.
The list follows the published quality guides of Saudi colleges. They differ, so what only some of them ask for is marked,
and the instructor can say that a document is not required.
"""

import hashlib
import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from functools import partial
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.utils import get_column_letter as letter

from .assessment import DISTRIBUTION, evaluate
from .files import new_file, save_new, save_over, stamp
from .form import LEFT
from .matrix import fit_page, put
from .model import Course, Student
from .report import BANNER, TODO, _right_to_left, _table

GRADES = "ABCDF"


@dataclass(frozen=True)
class Item:
    key: str
    folder: str
    en: str
    ar: str
    some: bool = False  # only some colleges ask for it
    tail: str = ""  # of the names of student samples
    graded: bool = False  # samples for each grade


ITEMS = (
    Item("specification", "01 Course specification", "Course specification", "توصيف المقرر"),
    Item("report", "02 Course report", "Course report (TP-154), completed", "تقرير المقرر (TP-154) مكتمل"),
    Item("exams", "03 Exams", "Exam and quiz papers", "أوراق أسئلة الاختبارات"),
    Item("answers", "04 Model answers", "Model answers and rubrics", "نماذج الإجابات ومعايير التصحيح"),
    Item("table", "05 Exam specification table", "Exam specification table", "جدول مواصفات الاختبارات"),
    Item("mid", "06 Midterm samples", "Midterm exam: samples of student answers", "الاختبار النصفي: عينات من إجابات الطلاب", tail="MidExam", graded=True),
    Item("final", "07 Final exam samples", "Final exam: samples of student answers", "الاختبار النهائي: عينات من إجابات الطلاب", tail="FinalExam", graded=True),
    Item("homework", "08 Homework samples", "Samples of assignments and homework", "عينات من الواجبات", tail="HW", graded=True),
    Item("work", "09 Projects and activities", "Samples of projects and activities", "عينات من المشاريع والأنشطة", tail="Project"),
    Item("results", "10 Student results", "Tables of student results", "جداول نتائج الطلاب"),
    Item("measurement", "11 Outcome measurement", "Measurement of the learning outcomes", "قياس مخرجات التعلم"),
    Item("survey", "12 Student survey", "Results of the student survey", "نتائج استبيان الطلاب"),
    Item("cv", "13 Instructor CV", "CV of the instructor", "السيرة الذاتية لأستاذ المقرر", some=True),
    Item("syllabus", "14 Syllabus", "Syllabus given to the students", "الخطة الدراسية الموزعة على الطلاب", some=True),
    Item("attendance", "15 Attendance", "Attendance records", "سجل الحضور", some=True),
    Item("materials", "16 Teaching materials", "Teaching materials", "المواد التعليمية", some=True),
    Item("standards", "17 Exam standards form", "Exam standards compliance form", "نموذج مطابقة معايير الاختبار", some=True),
    Item("marking", "18 Random sample marking", "Random sample marking form", "نموذج تصحيح العينة العشوائية", some=True),
)
PLACES = {i.key: i for i in ITEMS}
LIST = "Checklist.docx"
SYSTEM = {"thumbs.db", "desktop.ini"}

WORDS = {
    "en": {
        "title": "Course file checklist", "heads": ["No.", "Document", "Status", "Files", "Notes"],
        "there": "Included", "part": "Incomplete", "none": "Missing", "skip": "Not required",
        "blank": "Places in it are still to be completed.", "draft": "This is Mateen's draft, not the official form.",
        "lack": "No sample for: {}.", "want": "Some colleges ask for a tenth of the students: {}.", "some": "Only some colleges ask for it.",
        "count": "{} of {} documents are complete.", "course": "Course", "folder": "File name",
    },
    "ar": {
        "title": "قائمة تحقق ملف المقرر", "heads": ["م", "الوثيقة", "الحالة", "الملفات", "ملاحظات"],
        "there": "موجود", "part": "غير مكتمل", "none": "ناقص", "skip": "غير مطلوب",
        "blank": "بقيت فيه خانات لم تُكمل.", "draft": "هذه مسودة متين، وليست النموذج الرسمي.",
        "lack": "لا توجد عينة لتقدير: {}.", "want": "تطلب بعض الكليات عينات من عُشر الطلاب: {}.", "some": "تطلبه بعض الكليات فقط.",
        "count": "اكتملت {} من {} وثيقة.", "course": "المقرر", "folder": "اسم الملف",
    },
}  # fmt: skip

New = tuple[str, str, Callable[[Path], None]]  # a name, what tells one version from the next, and how to write it


def _digest(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy_of(path: Path, name: str = "") -> New:
    return name or path.name, _digest(path), partial(shutil.copyfile, path)


def _files(folder: Path) -> list[Path]:
    """What a person put there: not the files that Word and the system leave."""
    if not folder.is_dir():
        return []
    found = (p for p in folder.rglob("*") if not any(x[0] in ".~" for x in p.relative_to(folder).parts))
    return sorted(p for p in found if p.is_file() and p.name.lower() not in SYSTEM)


@dataclass
class CourseFile:
    folder: Path
    name: str  # CourseName-CourseNo-Section, before the name of every sample
    title: str
    tongue: str
    grades: tuple[str, ...]  # that a student of the course got
    students: int
    course: str = ""  # which course, year and semester it is of
    skipped: set[str] = field(default_factory=set)
    placed: dict[str, dict[str, list]] = field(default_factory=dict)  # by Mateen: the file, its stamp and its version
    kept: list[str] = field(default_factory=list)  # edited since, so the new version stands beside them
    _seen: dict[Path, tuple] = field(default_factory=dict)  # what the reports held when they were last read

    @classmethod
    def begin(cls, beside: Path, name: str, *about) -> "CourseFile":
        n = 1
        while True:
            folder = beside / (f"Course file {name}" + (f" {n}" if n > 1 else ""))
            try:
                folder.mkdir(mode=0o700)  # exams, answers and the work of students
                break
            except FileExistsError:
                n += 1
        for item in ITEMS:
            if not item.some:
                (folder / item.folder).mkdir()
        return cls(folder, name, *about)

    # --- Kept between one day and the next

    def kept_as(self) -> dict:
        return {
            "folder": str(self.folder), "name": self.name, "title": self.title, "tongue": self.tongue, "grades": list(self.grades),
            "students": self.students, "course": self.course, "skipped": sorted(self.skipped), "placed": self.placed,
        }  # fmt: skip

    @classmethod
    def back(cls, kept: object) -> "CourseFile | None":
        """None when the folder is gone, or what was kept makes no sense."""
        try:
            made = cls(Path(kept["folder"]), str(kept["name"]), str(kept["title"]), kept["tongue"], tuple(kept["grades"]), int(kept["students"]),
                       str(kept["course"]), {k for k in kept["skipped"] if k in PLACES}, {k: dict(v) for k, v in kept["placed"].items()})  # fmt: skip
            return made if made.tongue in WORDS and made.folder.is_absolute() and made.folder.is_dir() else None
        except (KeyError, TypeError, ValueError, AttributeError, OSError):
            return None

    # --- Files of Mateen

    def place(self, key: str, new: Sequence[New]) -> None:
        """A file that nobody touched gives its place to the new version. One that was edited stays, and the new one goes beside it."""
        folder = self.folder / PLACES[key].folder if key else self.folder
        mine = self.placed.setdefault(key, {})
        for name, version, write in new:
            old = mine.get(name)
            path = folder / (old[0] if old else name)
            if old and path.is_file():
                if old[2] == version:
                    continue
                if list(stamp(path)) == old[1]:
                    save_over(path, write)
                    mine[name] = [path.name, list(stamp(path)), version]
                    continue
                if key:
                    self.kept.append(path.name)
            if path.exists():
                path = new_file(folder, path.stem if not old else Path(name).stem, path.suffix)
            save_new(path, write)
            mine[name] = [path.name, list(stamp(path)), version]
        for name in set(mine) - {n for n, _, _ in new}:  # another report took its place
            path = folder / mine[name][0]
            if path.is_file() and list(stamp(path)) == mine[name][1]:
                path.unlink()
            del mine[name]

    # --- Files of the instructor

    def add(self, key: str, paths: Sequence[Path], grade: str = "") -> str:
        """Copies. A sample is named by its course and grade: the name of its file may be that of a student."""
        item = PLACES.get(key) if isinstance(key, str) else None
        if item is None or not isinstance(grade, str) or (len(grade) != 1 or grade not in GRADES if item.graded else grade != ""):
            return "value"
        folder, why = self.folder / item.folder, ""
        try:
            folder.mkdir(exist_ok=True)
            here = {_digest(p) for p in _files(folder)}
            for path in paths:
                if not path.is_file():
                    return "gone"
                if (made := _digest(path)) in here:
                    why = "twice"  # told: it may stand there under another grade
                    continue
                here.add(made)
                stem = "-".join(x for x in (self.name, grade, item.tail) if x) if item.tail else path.stem
                save_new(new_file(folder, stem, path.suffix.lower() if item.tail else path.suffix), partial(shutil.copyfile, path))
        except OSError:
            return "locked"
        return why

    def skip(self, key: str, yes: bool) -> str:
        if not isinstance(key, str) or key not in PLACES:
            return "value"
        (self.skipped.add if yes else self.skipped.discard)(key)
        return ""

    # --- What stands in the folder now

    def _report(self, path: Path) -> str:
        """Why a report is not finished yet, or nothing."""
        if path.suffix.lower() != ".docx":
            return ""
        now = stamp(path)
        if self._seen.get(path, (None,))[0] != now:
            try:
                doc = Document(path)
                text = "\n".join("".join(t.text or "" for t in p.iter(qn("w:t"))) for p in doc.element.body.iter(qn("w:p")))
                why = "draft" if BANNER in text else "blank" if any(x in text for x in (TODO, *LEFT.values())) else ""
            except Exception:  # not a Word file after all: it is there, and the instructor knows what it is
                why = ""
            self._seen[path] = now, why
        return self._seen[path][1]

    def _row(self, item: Item) -> dict:
        files = _files(self.folder / item.folder)
        row = {"item": item.key, "files": [p.name for p in files], "some": item.some, "why": "", "status": "there"}
        if item.graded:
            found = {m[1] for p in files if (m := re.search(rf"-([{GRADES}])[+-]?-{item.tail}\b", p.name))}
            row |= {"has": sorted(found), "lack": [g for g in self.grades if g not in found], "want": 0}
            if item.key == "homework":
                row["want"] = -(-self.students // 10)
        if not files:
            row["status"] = "skip" if item.key in self.skipped else "none"
        elif item.key == "report":
            why = [self._report(p) for p in files]
            if all(why):
                row |= {"status": "part", "why": "blank" if "blank" in why else "draft"}
        elif row.get("lack"):
            row["status"] = "part"
        return row

    def look(self) -> list[dict]:
        """Every document and how it stands, and the checklist made to say the same."""
        rows = [self._row(i) for i in ITEMS]
        try:
            self.place("", [(LIST, repr((self.title, self.name, self.tongue, rows)), partial(self._checklist, rows))])
        except OSError:
            pass  # open in Word: the next look writes it
        return rows

    def _checklist(self, rows: list[dict], path: Path) -> None:
        words, asked = WORDS[self.tongue], [r for r in rows if r["status"] != "skip" and not (r["some"] and r["status"] == "none")]
        doc = Document()
        doc.add_heading(words["title"], 0)
        doc.add_paragraph(f"{words['course']}: {self.title}")
        doc.add_paragraph(f"{words['folder']}: {self.name}")
        doc.add_paragraph(words["count"].format(sum(r["status"] == "there" for r in asked), len(asked)))
        lines = [words["heads"]]
        for n, (item, row) in enumerate(zip(ITEMS, rows, strict=True), 1):
            notes = [words[row["why"]]] if row["why"] else []
            if row["status"] != "skip":
                if row.get("lack"):
                    notes.append(words["lack"].format(", ".join(row["lack"])))
                if row.get("want"):
                    notes.append(words["want"].format(row["want"]))
                if item.some and row["status"] == "none":
                    notes.append(words["some"])
            lines.append([str(n), getattr(item, self.tongue), words[row["status"]], str(len(row["files"]) or "-"), " ".join(notes)])
        table = _table(doc, lines, widths=(0.4, 2.5, 0.9, 0.6, 1.9))
        if self.tongue == "ar":
            table._tbl.tblPr.insert_element_before(
                OxmlElement("w:bidiVisual"), "w:tblStyleRowBandSize", "w:tblStyleColBandSize", "w:tblW", "w:jc", "w:tblCellSpacing",
                "w:tblInd", "w:tblBorders", "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook",
            )  # fmt: skip
        _right_to_left(doc)
        doc.save(path)


# --- The two tables that Mateen makes for it


def _wide(ws, widths: Sequence[float]) -> None:
    for n, width in enumerate(widths, 1):
        ws.column_dimensions[letter(n)].width = width


def specification_table(course: Course) -> New:
    """Which outcome each exam measures, and with how many marks."""
    used = [a for a in course.assessments if any(i.assessment == a.id for i in course.items)]

    def write(path: Path) -> None:
        wb = Workbook()
        ws, last = wb.active, 2 + len(used)
        ws.title = "Table"
        for n, text in enumerate(("Outcome", "Text", *(a.name for a in used), "Share of the course"), 1):
            put(ws, 1, n, text, head=True)
        total, weight = len(course.clos) + 2, len(course.clos) + 3
        for r, clo in enumerate(course.clos, 2):
            put(ws, r, 1, clo.code)
            put(ws, r, 2, clo.text)
            for c, a in enumerate(used, 3):
                put(ws, r, c, sum((i.max for i in course.items if i.assessment == a.id and i.clo == clo.code), Fraction(0)))
        put(ws, total, 1, "Total marks")
        put(ws, weight, 1, "Weight in the course")
        for c, a in enumerate(used, 3):
            put(ws, total, c, f"=SUM({letter(c)}2:{letter(c)}{total - 1})", formula=True)
            put(ws, weight, c, a.weight / 100, fmt="0.0%")
        for r in range(2, total + 1):
            parts = "+".join(f"{letter(c)}{r}/{letter(c)}${total}*{letter(c)}${weight}" for c in range(3, last + 1))
            put(ws, r, last + 1, f"={parts}", formula=True, fmt="0.0%")
        ws.freeze_panes = "C2"
        _wide(ws, (20, 50, *[16] * len(used), 18))
        fit_page(ws)
        ws = wb.create_sheet("Questions")
        for n, text in enumerate(("Question", "Assessment", "Marks", "Outcome"), 1):
            put(ws, 1, n, text, head=True)
        names = {a.id: a.name for a in course.assessments}
        for r, i in enumerate(course.items, 2):
            for c, value in enumerate((i.id, names[i.assessment], i.max, i.clo), 1):
                put(ws, r, c, value, side="center" if c == 4 else None)
        ws.freeze_panes = "A2"
        _wide(ws, (20, 30, 10, 12))
        fit_page(ws)
        wb.save(path)

    return "Exam specification table.xlsx", repr((course.assessments, course.items, course.clos)), write


def results_table(course: Course, students: list[Student]) -> New:
    """How many students got each grade, in each section and in all. No student is named."""
    names = list(dict.fromkeys(s.section for s in students))
    groups = [(n, evaluate(course, [s for s in students if s.section == n])) for n in names] if len(names) > 1 else [(course.section, evaluate(course, students))]

    def write(path: Path) -> None:
        wb = Workbook()
        ws = wb.active
        ws.title = "Results"
        put(ws, 1, 1, "Grade", head=True)
        started, completed = len(DISTRIBUTION) + 2, len(DISTRIBUTION) + 3
        for r, grade in enumerate((*DISTRIBUTION, "Started the course", "Completed the course"), 2):
            put(ws, r, 1, grade)
        every = [*groups, *([("All sections", None)] if len(groups) > 1 else [])]
        for n, (name, results) in enumerate(every):
            c, whole = 2 + 2 * n, results is None
            put(ws, 1, c, name if whole else f"Section {name}", head=True)
            put(ws, 1, c + 1, "Share", head=True)
            counts = [None] * (completed - 1) if whole else [*(results.distribution[g] for g in DISTRIBUTION), results.started, results.completed]
            for r, count in enumerate(counts, 2):
                if whole:
                    put(ws, r, c, "=" + "+".join(f"{letter(2 + 2 * k)}{r}" for k in range(len(groups))), formula=True)
                else:
                    put(ws, r, c, count)
                put(ws, r, c + 1, f"=IF({letter(c)}${started}=0,0,{letter(c)}{r}/{letter(c)}${started})", formula=True, fmt="0.0%")
        ws.freeze_panes = "B2"
        _wide(ws, (24, *[14, 10] * len(every)))
        fit_page(ws)
        wb.save(path)

    return "Student results.xlsx", repr([(n, r.distribution, r.started, r.completed) for n, r in groups]), write


def survey_text(course: Course) -> list[New]:
    """What the instructor took from the survey into the report. The survey itself may name students, so it is not copied."""
    text = course.report.student_evaluation
    if not text:
        return []

    def write(path: Path) -> None:
        doc = Document()
        doc.add_heading("Student survey results", 0)
        doc.add_paragraph(f"{course.title} ({course.code}), {course.semester} {course.academic_year}")
        for line in text.splitlines():
            doc.add_paragraph(line)
        _right_to_left(doc)
        doc.save(path)

    return [("Student survey results.docx", text, write)]
