"""The bubble sheets of one sitting: read them, compare them with the key, and keep what the instructor approves.

What the page is given: names, numbers and ids, never places. Measured in docs/superpowers/specs/2026-12-25-exams-design.md.
"""

import re
import tempfile
import threading
from base64 import b64encode
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from fractions import Fraction
from io import BytesIO
from pathlib import Path

import pypdfium2
from openpyxl import Workbook
from openpyxl.utils import get_column_letter as letter
from PIL import Image

from .analysis import analyse
from .bubbles import PAGE, Form, NoSheet, Reading, draw, print_sheet, read
from .files import keep, new_file
from .hand import KINDS as PICTURES
from .hand import upright
from .marking import number as as_mark
from .marking import told
from .matrix import fit_page, put
from .model import InputError
from .roster import student_numbers
from .versions import Version

KINDS = PICTURES | {".pdf"}
MOST_PAGES = 400  # of one PDF
LONG = 2600  # dots on the long side of a page of a PDF
LETTERS = {"en": "ABCDE", "ar": "أبجده"}
LOOK = {
    "key": "The right answer may be wrong: more students chose {instead}, and they did better in the rest.",
    "hard": "Few students got it right.",
    "easy": "Nearly all got it right.",
    "against": "Those who got it right did worse in the rest.",
}
TRUE = {"en": ("T", "F"), "ar": ("صح", "خطأ")}


def letters(form: Form) -> list[str]:
    return list(TRUE[form.language] if form.options == 2 else LETTERS[form.language][: form.options])


def _page(path: Path, n: int) -> Image.Image:
    try:
        with pypdfium2.PdfDocument(path) as pdf:
            page = pdf[n]
            return page.render(scale=LONG / max(page.get_size()), grayscale=True).to_pil().convert("L")
    except (pypdfium2.PdfiumError, ValueError, ZeroDivisionError) as e:
        raise OSError(str(e)) from None


def _shown(picture: Image.Image, kind: str = "jpeg") -> str:
    out = BytesIO()
    picture.save(out, kind, **({"quality": 80} if kind == "jpeg" else {"optimize": True}))
    return f"data:image/{kind};base64,{b64encode(out.getvalue()).decode()}"


def seen_as(form: Form) -> str:
    """The empty sheet, small, for the page."""
    return _shown(draw(form, 4), "png")


def make(folder: Path, form: Form) -> Path:
    """The empty sheet, for the printer."""
    path = new_file(folder, "Answer sheet", ".pdf")
    print_sheet(form, path)
    return path


def works() -> bool:
    """Print a filled sheet, see it as a picture, read it: for the test of the packed program."""
    form = Form(3, 4)
    with tempfile.TemporaryDirectory() as folder:
        print_sheet(form, Path(folder) / "s.pdf")
        page = _page(Path(folder) / "s.pdf", 0)
    dots = page.width / 210
    for x, y in [form.number[n][n] for n in range(9)] + [form.answers[n][n] for n in range(3)]:
        page.paste(0, tuple(round(v * dots) for v in (x - 2, y - 2, x + 2, y + 2)))
    found = read(page)
    return found.form == form and found.number == "012345678" and found.answers == [0, 1, 2] and draw(form).size == (2520, 3564)


@dataclass
class Paper:
    id: int
    path: Path
    page: int | None = None  # of a PDF
    state: str = "new"  # new, read, approved, key; or why not: kind, broken, corners, strip, other (not the form or the exam of the first one),
    # unknown (of two versions, and their keys are not on this computer)
    found: Reading | None = None
    number: str = ""
    answers: list[int | None] | None = None  # -1: the student left it empty. In the order of the first version

    @property
    def version(self) -> str:
        form = self.found and self.found.form
        return "" if not form or not form.tag else "B" if form.second else "A"

    @property
    def name(self) -> str:
        return self.path.name if self.page is None else f"{self.path.name} ({self.page + 1})"


class Sheets:
    def __init__(self):
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stopped = False
        self._next = 1
        self.listed: tuple[str, set[str]] | None = None  # the class: the name of the file, and the numbers in it
        self.list_trouble = ""
        self.mark = Fraction(1)  # the last one given for all the questions
        self.progress: list[int] | None = None
        self.versions: Callable[[int], Version | None] = lambda code: None  # the keys of an exam with two versions, by its code
        self._empty()

    def _empty(self) -> None:
        self.papers: list[Paper] = []
        self.form: Form | None = None  # of the first version
        self.version: Version | None = None
        self.key: list[int | None] = []
        self.marks: list[Fraction] = []  # of each question
        self._saved: tuple[Path, tuple[int, int]] | None = None

    def status(self) -> dict:
        with self._lock:
            form, count = self.form, self._count()
            return {
                "papers": [self._told(p, count) for p in self.papers],
                "form": form and {"questions": form.questions, "options": form.options, "digits": form.digits, "language": form.language, "letters": letters(form)},
                "key": list(self.key),
                "mark": told(self.marks[0] if self.marks else self.mark) if len(set(self.marks)) < 2 else "",  # when all have the same
                "marks": [told(m) for m in self.marks],
                "total": told(sum(self.marks, Fraction(0))),
                "progress": self.progress,
                "class": {"name": self.listed[0] if self.listed else "", "size": len(self.listed[1]) if self.listed else 0, "trouble": self.list_trouble},
                "saved": self._saved[0].name if self._saved else "",
                "versions": bool(self.version),
                "analysis": self._analysis(),
            }

    def _analysis(self) -> dict | None:
        """What the approved sheets say about the questions."""
        kept = [p.answers for p in self.papers if p.state == "approved"]
        return analyse(kept, self.key, self.marks, self.form.options) if kept and self._whole() else None

    def _count(self) -> Counter:
        return Counter(p.number for p in self.papers if p.state in ("read", "approved"))

    def _told(self, paper: Paper, count: Counter) -> dict:
        student = paper.state in ("read", "approved")
        asks = sum(a is None for a in paper.answers) if student else 0
        score = told(sum((m for a, k, m in zip(paper.answers, self.key, self.marks, strict=True) if a == k), Fraction(0))) if student and self._whole() else ""
        return {"id": paper.id, "name": paper.name, "state": paper.state, "number": paper.number, "version": paper.version, "trouble": self._trouble(paper, count), "ask": asks, "score": score}

    def _trouble(self, paper: Paper, count: Counter) -> str:
        """About the number."""
        if paper.state not in ("read", "approved"):
            return ""
        if not paper.number.isdigit():
            return "unclear"
        if count[paper.number] > 1:
            return "twice"
        return "list" if self.listed and paper.number not in self.listed[1] else ""

    def _whole(self) -> bool:
        return bool(self.key) and None not in self.key

    def _paper(self, n: int) -> Paper | None:
        return next((p for p in self.papers if p.id == n), None)

    def paper(self, n: int) -> dict | None:
        with self._lock:
            paper = self._paper(n)
            if not paper:
                return None
            picture = paper.found.page if paper.found else None
            seen = self._told(paper, self._count())
        if picture is None and paper.state != "kind":  # what was given, so the instructor sees why it cannot be read
            try:
                picture = self._photo(paper)
                picture.thumbnail((1200, 1600))
            except OSError:
                picture = None
        answers = self._as_printed(paper, paper.answers or [])
        return {**seen, "picture": _shown(picture) if picture else "", "answers": answers, "unclear": [q for q, a in enumerate(answers, 1) if a is None], "key": self._as_printed(paper, self.key), "marks": paper.found.marks if paper.found else []}

    def crop(self, n: int, question: int) -> dict | None:
        """The place of one question on the straight sheet, large, and where it is on the page. 0: the university number."""
        with self._lock:
            paper = self._paper(n)
            found = paper.found if paper else None
            if not found or type(question) is not int or not 0 <= question <= found.form.questions:
                return None
        spots = [p for column in found.form.number for p in column] if question == 0 else found.form.answers[question - 1]
        far = 4 if question == 0 else 12  # the number of the question stands beside its bubbles
        x, y = [p[0] for p in spots], [p[1] for p in spots]
        box = max(0, min(x) - far), max(0, min(y) - 5), min(PAGE[0], max(x) + far), min(PAGE[1], max(y) + 5)
        wide, high = found.page.width / PAGE[0], found.page.height / PAGE[1]
        picture = found.page.crop((round(box[0] * wide), round(box[1] * high), round(box[2] * wide), round(box[3] * high)))
        return {"picture": _shown(picture), "place": [box[0] / PAGE[0], box[1] / PAGE[1], (box[2] - box[0]) / PAGE[0], (box[3] - box[1]) / PAGE[1]]}

    def _as_printed(self, paper: Paper, answers: list) -> list:
        """In the order of the paper the student had."""
        return self.version.to_second(answers) if paper.version == "B" and paper.state in ("read", "approved", "key") else answers

    # --- The pictures

    def take(self, paths: list[Path]) -> None:
        with self._lock:
            if self.progress:
                return
            here = {p.path for p in self.papers}
            for path in dict.fromkeys(paths):
                if path in here:
                    continue
                kind, pages = path.suffix.lower(), [None]
                if kind == ".pdf":
                    try:
                        with pypdfium2.PdfDocument(path) as pdf:
                            pages = list(range(min(len(pdf), MOST_PAGES)))
                    except (pypdfium2.PdfiumError, OSError):
                        pass  # told as broken when it is read
                for page in pages:
                    self.papers.append(Paper(self._next, path, page, "new" if kind in KINDS else "kind"))
                    self._next += 1
            waiting = [p for p in self.papers if p.state == "new"]
            if waiting:
                self.progress, self._stopped = [0, len(waiting)], False
                self._thread = threading.Thread(target=self._read, args=(waiting,))
                self._thread.start()

    @staticmethod
    def _photo(paper: Paper) -> Image.Image:
        if paper.path.suffix.lower() == ".pdf":
            return _page(paper.path, paper.page or 0)
        return upright(paper.path)

    def _read(self, papers: list[Paper]) -> None:
        try:
            for n, paper in enumerate(papers, 1):
                if self._stopped:
                    break
                found, state = None, "read"
                try:
                    found = read(self._photo(paper))
                except NoSheet as e:
                    state = e.why
                except Exception:  # a damaged picture fails in many ways, and the next one may be good
                    state = "broken"
                with self._lock:
                    if found:
                        paper.found, paper.number, paper.answers = found, found.number, list(found.answers)
                        state = self._belongs(paper)
                    paper.state, self.progress = state, [n, len(papers)]
        finally:
            with self._lock:
                self.papers = [p for p in self.papers if p.state != "new"]  # stopped: they can be chosen again
                self.progress = None

    def _belongs(self, paper: Paper) -> str:
        """Its state. The first sheet tells what the others are, and with two versions the key and the marks too."""
        form = replace(paper.found.form, tag=paper.found.form.code)
        if self.form not in (None, form):
            return "other"
        if self.form is None:
            version = self.versions(form.code) if form.tag else None
            if form.tag and (not version or (version.options, len(version.key)) != (form.options, form.questions)):
                return "unknown"
            self.form, self.version = form, version
            self.key = list(version.key) if version else [None] * form.questions
            self.marks = list(version.marks) if version else [self.mark] * form.questions
        if paper.version == "B":
            paper.answers = self.version.to_first(paper.answers)
        return "read"

    def stop(self) -> None:
        self._stopped = True

    def close(self) -> None:
        self.stop()
        if self._thread:
            self._thread.join()

    def clear(self) -> None:
        """The next exam. The file of this one stays where it is, and so does the class list."""
        with self._lock:
            if not self.progress:
                self._empty()

    def drop(self, n: int) -> str:
        """A picture that was taken twice, for example. The picture itself is not touched."""
        with self._lock:
            paper = self._paper(n)
            if self.progress or not paper:
                return "busy" if self.progress else "value"
            before = self.papers
            return self._change(lambda: setattr(self, "papers", [p for p in before if p is not paper]), lambda: setattr(self, "papers", before))

    def set_class(self, path: Path) -> None:
        try:
            self.listed, self.list_trouble = (path.name, student_numbers(path)), ""
        except InputError as e:
            self.list_trouble = " ".join(e.problems)

    # --- The right answers

    def set_key(self, question: int, choice: int) -> str:
        with self._lock:
            if self.progress:
                return "busy"
            if not self.form or not _place(question - 1, len(self.key)) or not _place(choice, self.form.options):
                return "value"
            return self._new_key([choice if n == question else k for n, k in enumerate(self.key, 1)])

    def key_from(self, n: int) -> str:
        """The instructor filled one of the sheets with the right answers. What is not clear on it stays open."""
        with self._lock:
            paper = self._paper(n)
            if self.progress:
                return "busy"
            if not paper or paper.state != "read":
                return "value"
            before = [(p, p.state) for p in self.papers]
            for p in self.papers:
                if p.state == "key":
                    p.state = "read"
            paper.state = "key"
            why = self._new_key([k if k != -1 else None for k in paper.answers])
            if why:
                for p, state in before:
                    p.state = state
            return why

    def _new_key(self, key: list[int | None]) -> str:
        before = self.key
        if None in key and any(p.state == "approved" for p in self.papers):
            return "key"  # marks are kept already
        return self._change(lambda: setattr(self, "key", key), lambda: setattr(self, "key", before))

    def fits(self, answers: tuple[int, list[int], list[Fraction]] | None) -> bool:
        """The exam Mateen wrote has as many questions and options as these sheets, and they do not have its key and marks yet.
        Sheets of two versions brought their own."""
        with self._lock:
            return bool(answers and self.form and not self.version and (self.form.options, self.form.questions) == (answers[0], len(answers[1])) and (self.key, self.marks) != answers[1:])

    def take_exam(self, answers: tuple[int, list[int], list[Fraction]] | None) -> str:
        """Its key and marks, together."""
        with self._lock:
            if self.progress:
                return "busy"
            if not self.fits(answers):
                return "value"
            before = self.key, self.marks

            def put_in(key, marks) -> None:
                self.key, self.marks = key, marks

            return self._change(lambda: put_in(list(answers[1]), list(answers[2])), lambda: put_in(*before))

    def results(self) -> dict[str, list[Fraction]]:
        """The marks of the approved sheets, question by question, by university number."""
        with self._lock:
            return {p.number: [m if a == k else Fraction(0) for a, k, m in zip(p.answers, self.key, self.marks, strict=True)] for p in self.papers if p.state == "approved"}

    def set_mark(self, text: str, question: int | None = None) -> str:
        """Of one question, or of all."""
        with self._lock:
            mark, before = as_mark(text), (self.mark, self.marks)
            if not mark or question is not None and (type(question) is not int or not _place(question - 1, len(self.marks))):
                return "value"
            now = (mark, [mark] * len(self.marks)) if question is None else (self.mark, [mark if n == question else m for n, m in enumerate(self.marks, 1)])

            def put_in(mark, marks) -> None:
                self.mark, self.marks = mark, marks

            return self._change(lambda: put_in(*now), lambda: put_in(*before))

    # --- The instructor's yes

    def approve(self, n: int, number: str, answers: list) -> str:
        """Saved at once. Returns why it was not."""
        with self._lock:
            paper = self._paper(n)
            if self.progress:
                return "busy"
            if not paper or paper.state not in ("read", "approved") or not self.form:
                return "value"
            if not self._whole():
                return "key"
            number = str(number).strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
            if not re.fullmatch(rf"[0-9]{{{self.form.digits}}}", number):
                return "value"
            if not isinstance(answers, list) or len(answers) != len(self.key) or not all(a == -1 or _place(a, self.form.options) for a in answers):
                return "value"
            if paper.version == "B":
                answers = self.version.to_first(answers)
            if any(p.number == number for p in self.papers if p is not paper and p.state in ("read", "approved")):
                return "twice"
            before = paper.number, paper.answers, paper.state

            def put_in(number, answers, state) -> None:
                paper.number, paper.answers, paper.state = number, answers, state

            return self._change(lambda: put_in(number, answers, "approved"), lambda: put_in(*before))

    def approve_clear(self) -> str:
        """All the sheets on which nothing is empty or in doubt. Their numbers were seen by nobody, so the class list has to know them."""
        with self._lock:
            if self.progress:
                return "busy"
            if not self._whole():
                return "key"
            if not self.listed:
                return "class"
            count = self._count()
            clear = [p for p in self.papers if p.state == "read" and None not in p.answers and not self._trouble(p, count)]

            def become(state: str) -> None:
                for p in clear:
                    p.state = state

            return self._change(lambda: become("approved"), lambda: become("read")) if clear else ""

    def _change(self, do, undo) -> str:
        """Change it here and in the file, or in neither."""
        do()
        try:
            if self._saved or any(p.state == "approved" for p in self.papers):
                self._save()
        except OSError:
            undo()
            return "locked"
        return ""

    def _save(self) -> None:
        kept = [p for p in self.papers if p.state == "approved"]
        folder = self._saved[0].parent if self._saved else kept[0].path.parent
        says, count = letters(self.form), len(self.key)
        last, total = letter(count + 1), count + 2
        book = Workbook()
        ws = book.active
        ws.title = "Sheets"
        for col, title in enumerate(("University number", *range(1, count + 1), "Total", "Picture", *(["Version"] if self.version else [])), 1):
            put(ws, 1, col, title, head=True)
        for row, title, line in ((2, "Right answer", [says[k] for k in self.key]), (3, "Mark", self.marks)):
            for col, value in enumerate((title, *line), 1):
                put(ws, row, col, value)
        put(ws, 3, total, f"=SUM(B3:{last}3)", formula=True)
        for row, paper in enumerate(sorted(kept, key=lambda p: p.number), 4):
            put(ws, row, 1, paper.number)
            for col, a in enumerate(paper.answers, 2):
                put(ws, row, col, "-" if a == -1 else says[a])
            put(ws, row, total, f"=SUMPRODUCT((B{row}:{last}{row}=B$2:{last}$2)*B$3:{last}$3)", formula=True)
            put(ws, row, total + 1, paper.name)
            if self.version:
                put(ws, row, total + 2, paper.version)
        for col in range(1, total + 3):
            ws.column_dimensions[letter(col)].width = 20 if col == 1 else 30 if col > total else 9 if col == total else 5.5
        ws.freeze_panes = "B4"
        fit_page(ws)
        self._questions(book, says, len(kept))
        self._saved = keep(self._saved, folder, "sheets", book.save)

    def _questions(self, book: Workbook, says: list[str], size: int) -> None:
        """A page on the questions, with no student in it."""
        found = self._analysis()
        if not found or not found["enough"]:
            return
        ws = book.create_sheet("Questions")
        for col, title in enumerate(("Question", "Right answer", "Right (%)", *says, "Empty", "Look at"), 1):
            put(ws, 1, col, title, head=True)
        for row, q in enumerate(found["questions"], 2):
            column = letter(q["n"] + 1)
            where = f"Sheets!${column}$4:${column}${size + 3}"
            put(ws, row, 1, q["n"])
            put(ws, row, 2, says[q["right"]])
            put(ws, row, 3, f"=ROUND(100*COUNTIF({where},B{row})/{size},0)", formula=True)
            for col in range(4, 4 + len(says)):
                put(ws, row, col, f"=COUNTIF({where},{letter(col)}$1)", formula=True)
            put(ws, row, 4 + len(says), f'=COUNTIF({where},"-")', formula=True)
            put(ws, row, 5 + len(says), " ".join(LOOK[f].format(instead=says[q["instead"]]) for f in q["flags"]))
        for col in range(1, 6 + len(says)):
            ws.column_dimensions[letter(col)].width = 90 if col == 5 + len(says) else 13 if col < 4 else 8
        ws.freeze_panes = "B2"
        fit_page(ws)

    @property
    def saved(self) -> Path | None:
        return self._saved[0] if self._saved else None


def _place(value: object, size: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < size
