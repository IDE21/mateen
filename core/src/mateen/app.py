"""Mateen in a window: read the course files, check them, make the report, open it.

A trial of the desktop app: one report, with or without the model on this computer.
The page can call the public methods of App and nothing else. It is given file names, never places.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from base64 import b64encode
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

from . import chat, review, shelf, transfer, update
from .assessment import Change, Results, close_calls, compare, evaluate
from .bubbles import Form
from .check import PAPER, write_check
from .cli import build, load, read_files
from .coursefile import PLACES, CourseFile, copy_of, results_table, specification_table, survey_text
from .drafts import decide, facts, fingerprint, places, suggest, view_drafts, write_drafts
from .engine import EngineError, LocalModel
from .example import Example
from .fetch import Fetch, FetchError
from .form import Filled, check_form
from .examcheck import OwnExam
from .files import new_file, save_over, save_own, sheet_names, stamp
from .hand import KINDS as PICTURES
from .hand import Desk
from .inputs import load_course
from .intake import Question, read_questions, read_specification
from .last import Last, read_last
from .marking import Marker, told
from .model import ABSENT, EXCUSED, NOT_CHOSEN, Course, InputError, Student
from .office import BOOKS
from .propose import Interrupted, propose
from .questions import KINDS as LECTURES
from .questions import Exam
from .names import ENDS, in_arabic, output_names, without_number
from .report import percent, report_filename
from .repair import mend, wrong
from .roster import Listed, load_roster
from .sections import Section, following, valid
from .sheets import KINDS as SHEETS
from .sheets import Sheets, make, seen_as
from .sorting import kind_of
from .survey import Survey, TooFew, read_survey, summary
from .template import write_template
from .look import look
from .words import marks_sheet

HERE = Path(__file__).parent
QUIET = 300  # seconds without a message before the model of the conversation ends: it holds 3 GB
EXCEL_WAIT = 2  # seconds between looks at whether Excel has closed the check workbook
ALL = "Excel, Word and PDF (*.xlsx;*.xlsm;*.docx;*.pdf)"
KINDS = {  # what the page may ask for, and the file types offered
    "files": (ALL,),  # everything of the course together
    "specification": (ALL,),
    "papers": (ALL,),  # one or more
    "students": (ALL,),
    "course": ("Course file (*.toml;*.xlsx)",),
    "grades": (ALL,),
    "section": (ALL,),  # the marks of other sections of the course, one file for each
    "drafts": ("Excel (*.xlsx)",),
    "model": ("Model (*.gguf)",),
    "pictures": (f"Pictures ({';'.join(f'*{kind}' for kind in sorted(PICTURES))})",),  # of handwritten answers, one or more
    "sheets": (f"Pictures and PDF ({';'.join(f'*{kind}' for kind in sorted(SHEETS))})",),  # filled bubble sheets, one or more
    "lectures": (f"Lectures ({';'.join(f'*{kind}' for kind in sorted(LECTURES))})",),  # to write exam questions from, one or more
    "own": (ALL,),  # an exam that the instructor wrote, to look over
    "earlier": (ALL,),  # exams given before, to find a question asked again. One or more
    "last": ("Word (*.docx)",),  # the report of the last offering
    "form": ("Word (*.docx)",),  # an empty copy of the official course report form
    "survey": (ALL,),  # what the students answered about the course
    "class": (ALL,),  # the numbers of the students, for the bubble sheets
    "evidence": ("All files (*.*)",),  # for the course file: scans, projects, anything
}
LEFT_OUT = {  # what a file is that has no place among the course files, by its kind
    "old": "this is the old format of Word or Excel. Open it, save it as .docx or .xlsx, and choose that.",
    "report": "this is a course report, not an exam. For last time's results, give it to Mateen in the check, under last time.",
    "other": "no outcomes, questions, students or marks were found in it, so it was left out.",
    "shut": "the file cannot be opened, so it was left out.",
    "unknown": "this is not a Word, Excel or PDF file, so it was left out.",
}
MANY = {"papers", "files", "section", "pictures", "sheets", "lectures", "evidence", "earlier"}  # several files at once
# What stays the same from one course to the next. It is kept on this computer and offered, never filled in unasked.
REPEATS = ("academic_year", "semester", "instructor", "coordinator", "mastery_threshold", "source", "location")

# The form of the project's owner, and the names of its three questions there. Who changes a question must change its name here.
RATINGS = "https://docs.google.com/forms/d/e/1FAIpQLSet2-N1yyjuG62RnMsBk4gI5yJgmaW0rpbwnxIY3RuhKdqXFg/viewform"
STARS, WORDS, MADE = "entry.2097667647", "entry.14712370", "entry.1260058610"
UNDO = 50  # changes that can be taken back
TOLD = 100  # wrong cells that the page shows at once
COMMENT = 600  # letters: it goes in an address, and those have a limit


def _memory() -> Path:
    """Where Mateen keeps the place of the model and the facts that repeat."""
    if os.name == "nt":
        home = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    elif sys.platform == "darwin":
        home = Path.home() / "Library" / "Application Support"
    else:
        home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return home / "Mateen" / "settings.json"


def _bundled_engine() -> str:
    """llama-server beside the packed program, or the installed one."""
    name = "llama-server.exe" if os.name == "nt" else "llama-server"
    packed = Path(getattr(sys, "_MEIPASS", HERE)) / "engine" / name
    return str(packed) if packed.is_file() else "llama-server"


def _open(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=False)


def _new_folder(beside: Path, course: Course) -> Path:
    """A folder of its own for each run, so a file the instructor edited is never replaced."""
    n, name = 1, "مخرجات متين" if in_arabic(course) else "Mateen output"
    while True:
        folder = beside / (name if n == 1 else f"{name} {n}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            n += 1


class App:
    def __init__(self, engine: str | None = None, memory: Path | None = None):
        self._engine = engine or _bundled_engine()
        self._files: dict[str, Path] = {}
        self._ask = lambda kind: None  # opens the file window; set by main
        self._quit = lambda: None  # closes the window; set by main
        self._asked = 0  # how many times ideas were given: asked for again, they are other ideas
        self._ideas_for: tuple[str, list[dict]] | None = None  # what the last ideas were asked for, and the results they were for
        self._offer: update.Offer | None = None  # a newer Mateen
        self._setup: Fetch | None = None  # its installer, on the way
        self._update_file: Path | None = None  # here and checked: main runs it when the window has closed
        self._update_trouble = ""
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._local: LocalModel | None = None
        self._stopped = False
        self._linking: dict | None = None  # the model at work while the instructor checks
        self._linker: threading.Thread | None = None
        self._talker: LocalModel | None = None  # the model of the free conversation
        self._talking = threading.Lock()  # one message at a time
        self._quiet: threading.Timer | None = None
        self._hand = Desk(self._engine, (memory or _memory()).parent / "model")  # handwritten answers
        self._marker = Marker(self._engine, self._hand)
        self._sheets = Sheets()
        self._exam = Exam(self._engine, memory.parent / "exam.json" if memory else None)
        self._sheets.versions = self._exam.versions.get
        self._own = OwnExam(self._engine, self._exam.bank)
        self._outlined: tuple | None = None  # the outline of the course file, and which file it was
        self._shown: tuple | None = None  # the marks that the page showed before they are written
        self._out: Path | None = None
        self._papers: list[Path] = []
        self._seen: tuple[int, int] | None = None  # the check workbook as the page last saw it
        self._approved = False
        self._last: Last | None = None  # read, and waiting for a yes
        self._kept: list[str] = []  # about the linking: an edit does not clear them
        self._memory = memory
        self._remembering = threading.RLock()
        self._undo: list[bytes] = []  # the check workbook before each change, the last one last
        self._first: dict[str, str] = {}  # the outcome of each question as Mateen read or proposed it
        self._about: tuple | None = None  # what the list of courses says of the open one
        self._paper_of: dict[Path, str] = {}  # the assessment of a paper, when the instructor said it
        self._aside: dict[Path, str] = {}  # files that are used for nothing, and what they are
        self._ids: dict[Path, int] = {}  # the page knows a file by its number
        self._inside: dict[tuple, dict] = {}  # what was found in each file
        self._reset("files")
        model = self._remembered().get("model")
        if isinstance(model, str) and Path(model).is_file():
            self._files["model"] = Path(model)
        kept = self._remembered()
        self._tour, self._rate = bool(memory) and kept.get("tour") is not True, bool(memory) and "rated" not in kept  # what to offer
        form = self._remembered().get("form")  # the same for every course
        if isinstance(form, str) and form and Path(form).is_file():
            self._files["form"] = Path(form)
        self._formwhy = ""
        self._section, self._sections = "", []  # the name of the first section, and the others
        self._others: list[Path] = []  # marks of other sections, waiting like the rest
        self._made: list[str] = []  # grade files just made for sections whose list had no marks
        self._waiting: dict[str, Path] = {}  # given with the course files, and used once those are approved
        self._gradeswhy = ""
        self._survey_file: Path | None = None
        self._survey: Survey | None = None  # read. It holds no student
        self._example: Example | None = None  # the invented course, while it is open
        self._sources: tuple[Path | None, list[Path]] = None, []  # the specification and the exam papers that the course file was read from
        self._used: tuple | None = None  # the files, as saved then, that the report on the page was made of
        self._said: list[str] = []  # the notes of that report
        self._told: tuple | None = None  # the course, students and results that the report on the page was made of
        kept = self._remembered().get("coursefiles")  # the one worked on last comes last
        self._course_files = [f for x in kept if (f := CourseFile.back(x))] if isinstance(kept, list) else []
        self._fetch = self._new_fetch()
        self._getting, self._trouble = False, ""
        self._alone = False  # the download began by itself
        if self._memory and "model" not in self._files and self._fetch.ready():
            self._files["model"] = self._fetch.path

    def _remembered(self) -> dict:
        try:
            with self._remembering:  # Windows does not replace a file that is being read
                kept = json.loads(self._memory.read_text(encoding="utf-8")) if self._memory else {}
        except (OSError, ValueError):
            kept = {}
        return kept if isinstance(kept, dict) else {}

    def _remember(self, **kept) -> None:
        if self._memory:
            with self._remembering:  # the download has a thread of its own
                text = json.dumps(self._remembered() | kept, ensure_ascii=False, indent=1)
                try:
                    save_own(self._memory, lambda made: made.write_text(text, encoding="utf-8"))
                except OSError:
                    pass  # only a convenience

    def _reset(self, phase: str) -> None:
        self._phase, self._step = phase, ""
        self._problems: list[str] = []
        self._notes: list[str] = []
        self._outputs: dict[str, str] = {}  # the kind of each file by its name, the main one first
        self._results: list[dict] = []
        self._left: list[str] = []  # places in the official form that stay with the instructor
        self._drafts: tuple[Path, dict[str, Path]] | None = None  # suggestions, and the files they were made for
        self._signed = False  # the instructor looked at the figures and the texts of this report, and said yes

    def _inputs(self) -> tuple:
        """The course and the marks as they are now: each file by name, and when it was saved."""
        files = [("", self._files.get("course")), ("", self._files.get("grades")), *((s.name, s.path) for s in self._sections)]
        saved = []
        for _, path in files:
            try:
                saved.append(stamp(path) if path else None)
            except OSError:  # taken away
                saved.append(None)
        return files, saved

    def _outdated(self) -> None:
        """Results of other marks leave the page, for they would stand beside the new file. The report stays in its folder."""
        if self._phase != "done" or not self._used:
            return
        (files, saved), (files_now, saved_now) = self._used, self._inputs()
        if files != files_now or any(now not in (None, then) for then, now in zip(saved, saved_now, strict=True)):  # a file that is gone says nothing new
            problems, notes = self._problems, [n for n in self._notes if n not in self._said]
            self._reset("review")
            self._problems, self._notes, self._told, self._used = problems, notes, None, None

    def status(self) -> dict:
        self._outdated()
        return {
            "phase": self._phase,
            "step": self._step,
            "ready": {"course", "grades"} <= set(self._files) and self._phase != "working" and not self._at_hand(),
            "linking": self._linking["progress"] if self._linking else None,
            "approved": self._approved,
            "check": self._checkable() is not None,
            "files": {k: p.name for k, p in self._files.items()}
            | ({"papers": "، ".join(p.name for p in self._papers)} if self._papers else {}),
            "problems": self._problems,
            "notes": [*self._kept, *self._notes],
            "outputs": list(self._outputs),
            "kinds": dict(self._outputs),
            "results": self._results,
            "left": self._left,
            "formwhy": self._formwhy,
            "waiting": {k: "، ".join(p.name for p in (p, *(self._others if k == self._joined() else ()))) for k, p in self._waiting.items()},
            "section": self._section,
            "sections": [{"name": s.name, "file": s.path.name} for s in self._sections],
            "madesections": self._made,
            "gradeswhy": self._gradeswhy,
            "tour": self._tour,
            "rate": self._rate and not self._example,
            "example": self._example is not None,
            "survey": self._survey_file.name if self._survey_file else "",
            "getting": {
                "state": "" if not self._getting else "checking" if self._fetch.checking else "getting",
                "done": self._fetch.done,
                "all": self._fetch.size,
                "trouble": self._trouble,
                "alone": self._alone,
            },
            "update": self._update_status(),
            "hand": self._hand.status(),
            "marking": self._marker.status(),
            "sheets": self._sheets.status() | {"offer": self._sheets.fits(self._exam.answers())},
            "outline": self._outline(),
            "exam": self._exam.status(),
            "own": self._own_status(),
            "folder": self._out.name if self._out else "",
            "given": self._given(),
            "undo": len(self._undo),
            "signed": self._signed,
        }

    # --- The courses, to go on with one where it stood

    def _entries(self) -> list[dict]:
        return shelf.held(self._remembered().get("courses"))

    def courses(self) -> list[dict]:
        """The one worked on last first."""
        now = self._checkable()
        return [shelf.told(e) | {"now": bool(now) and e["path"] == str(now)} for e in self._entries()]

    def _end(self, phase: str) -> None:
        """Kept first and told after: who sees the end may look at the list of courses at once."""
        try:
            self._note(phase=phase)
        finally:
            self._phase = phase

    def _note(self, seen: dict | None = None, phase: str = "") -> None:
        """Keep where the open course stands. The invented one is not kept."""
        path = self._checkable()
        if not self._memory or self._example or not path:
            return
        try:
            if seen or not self._about or self._about[0] != path:
                seen = seen or review.view(path)
                word = {f: seen["course"].get(f, {"value": ""})["value"] for f in ("title", "code", "section")}
                self._about = path, word | {"open": sum(not q["checked"] for q in seen["questions"])}
        except (InputError, OSError):
            return
        place = lambda p: str(p) if p else ""  # noqa: E731
        specification, papers = self._files.get("specification"), self._papers
        entry = self._about[1] | {
            "path": str(path), "approved": shelf.as_saved(path) if self._approved else None, "signed": self._signed, "first": self._first,
            "specification": place(specification), "papers": [[str(p), self._paper_of.get(p, "")] for p in papers],
            "grades": place(self._files.get("grades")), "students": place(self._files.get("students")), "sections": [[s.name, str(s.path)] for s in self._sections],
            "waiting": {k: str(p) for k, p in self._waiting.items()}, "others": [str(p) for p in self._others], "survey": place(self._survey_file),
        }  # fmt: skip
        entry["report"] = None
        if (phase or self._phase) == "done" and self._outputs and self._out:
            entry["report"] = {"out": str(self._out), "outputs": self._outputs, "left": self._left, "drafts": place(self._drafts and self._drafts[0]),
                               "used": [shelf.as_saved(shelf.there(p)) for p in shelf.inputs(entry)]}  # fmt: skip
        with self._remembering:
            if entries := shelf.put(self._entries(), json.loads(json.dumps(entry)), time.time()):
                self._remember(courses=entries)

    def open_course(self, which: str) -> dict:
        """One of the list, as it was left. What changed in its files meanwhile is seen: the yes and the results hold only for the same files."""
        with self._lock:
            entry = next((e for e in self._entries() if shelf.sign(e["path"]) == which), None)
            if entry and shelf.there(entry["path"]) and self._phase != "working":
                self._bring_back(entry)
        return self.status()

    def _bring_back(self, entry: dict) -> None:
        there, approved, report = shelf.there, shelf.approved(entry), shelf.reported(entry)
        self._forget_files()
        self._open_course(Path(entry["path"]))
        if path := there(entry.get("specification")):
            self._files["specification"] = path
        for place, name in entry.get("papers") or []:
            if path := there(place):
                self._papers.append(path)
                if name:
                    self._paper_of[path] = name
        self._sources = self._files.get("specification"), list(self._papers)
        self._survey_file = there(entry.get("survey"))
        self._first = {str(k): str(v) for k, v in (entry.get("first") or {}).items()}
        if not approved:
            self._waiting = {k: p for k, place in (entry.get("waiting") or {}).items() if (p := there(place))}
            self._others = [p for place in entry.get("others") or [] if (p := there(place))]
            if path := there(entry.get("grades")):  # they were in use before the check was changed
                self._waiting["grades"] = path
                self._others += [p for _, place in entry.get("sections") or [] if (p := there(place))]
            return
        self.approve()
        for kind in ("grades", "students"):
            if path := there(entry.get(kind)):
                self._files[kind] = path
        self._sections = [Section(name, p) for name, place in entry.get("sections") or [] if (p := there(place))]
        if report and self._approved:
            try:
                course, students, results = load(self._files["course"], self._files["grades"], lambda text: None, tuple(self._sections))
            except (InputError, OSError):
                return
            self._phase, self._out, self._outputs, self._left = "done", Path(report["out"]), dict(report["outputs"]), list(report.get("left") or [])
            self._results, self._told, self._used, self._signed = _told_results(course, students, results), (course, students, results), self._inputs(), entry.get("signed") is True
            if path := there(report.get("drafts")):
                self._drafts = path, self._files | {"more": tuple(self._sections)}
            self._note()

    def forget_course(self, which: str) -> list[dict]:
        """Off the list. Its files stay where they are."""
        self._remember(courses=[e for e in self._entries() if shelf.sign(e["path"]) != which])
        return self.courses()

    # --- The files that were given, one by one

    def _given(self) -> list[dict]:
        rows = [("specification", self._files.get("specification")), *(("paper", p) for p in self._papers)]
        rows += [("marks", p) for p in (*(p for k, p in self._waiting.items() if k != "drafts"), *self._others)]
        rows += [("survey", self._survey_file), *((k, p) for p, k in self._aside.items())]
        return [{"id": self._ids.setdefault(p, len(self._ids) + 1), "name": p.name, "kind": kind} | self._found_in(kind, p) for kind, p in rows if p]

    def _found_in(self, kind: str, path: Path) -> dict:
        """Read once, and again only when the file changed or the paper was given to another assessment."""
        if kind not in ("specification", "paper"):
            return {"why": ""}
        above = self._files.get("specification")
        about = (kind, path, tuple(shelf.as_saved(path) or ()), *(() if kind == "specification" or not above else (above, tuple(shelf.as_saved(above) or ()), self._paper_of.get(path, ""))))
        if about not in self._inside:
            self._inside[about] = self._look_in(kind, path, above)
        return self._inside[about]

    def _look_in(self, kind: str, path: Path, above: Path | None) -> dict:
        try:
            if kind == "specification":
                spec = read_specification(path)
                return {"why": "" if spec.clos else "empty", "outcomes": len(spec.clos), "topics": len(spec.topics),
                        "assessments": [{"name": a.name, "weight": "" if a.weight is None else f"{float(a.weight):g}"} for a in spec.assessments]}  # fmt: skip
            names = [a["name"] for a in self._found_in("specification", above).get("assessments", [])] if above else []
            said = self._paper_of.get(path, "")
            questions = read_questions(path, names, [])
            of = [said] if said else [n for n in names if any(q.assessment == n for q in questions)]
            return {"why": "", "questions": len(questions), "assessment": of, "said": bool(said)}
        except InputError as e:
            return {"why": "unread", "says": " ".join(e.problems), "assessment": [self._paper_of[path]] if path in self._paper_of else []}
        except Exception as e:  # reading it for the course says more
            return {"why": "unread", "says": f"{type(e).__name__}: {e}", "assessment": []}

    def _file(self, n: int) -> Path | None:
        return next((p for p, own in self._ids.items() if own == n and type(n) is int), None) if self._phase != "working" else None

    def _take_out(self, path: Path) -> None:
        if self._files.get("specification") == path:
            del self._files["specification"]
        self._papers = [p for p in self._papers if p != path]
        self._waiting = {k: p for k, p in self._waiting.items() if p != path}
        self._others = [p for p in self._others if p != path]
        if self._others and not {"grades", "students"} & set(self._waiting):
            self._waiting["grades"] = self._others.pop(0)
        if self._survey_file == path:
            self._survey_file = self._survey = None
        self._aside.pop(path, None)

    def file_drop(self, n: int) -> dict:
        """Out of the course. The file itself stays where it is."""
        if path := self._file(n):
            self._take_out(path)
            self._paper_of.pop(path, None)
            self._note()
        return self.status()

    def file_kind(self, n: int, kind: str) -> dict:
        """The instructor knows better what a file is."""
        path = self._file(n)
        if path and kind in ("specification", "paper", "marks", "survey", "form", "none"):
            self._take_out(path)
            if kind == "specification":
                if old := self._files.get("specification"):
                    self._aside[old] = "none"
                self._files["specification"] = path
            elif kind == "paper":
                self._papers.append(path)
            elif kind == "marks":
                if {"grades", "students"} & set(self._waiting):
                    self._others.append(path)
                else:
                    self._waiting["grades" if marks_sheet(sheet_names(path)) else "students"] = path
            elif kind == "survey":
                self._survey_file, self._survey = path, None
            elif kind == "form":
                self._take_form(path)
            if kind == "none" or kind == "form" and self._files.get("form") != path:
                self._aside[path] = "none"
            self._note()
        return self.status()

    def file_assessment(self, n: int, name: str) -> dict:
        """Which assessment the paper is. Nothing: Mateen finds it in the paper."""
        path, above = self._file(n), self._files.get("specification")
        names = [a["name"] for a in self._found_in("specification", above).get("assessments", [])] if above else []
        if path in self._papers and name in ("", *names):
            self._paper_of.pop(path, None)
            if name:
                self._paper_of[path] = name
            self._note()
        return self.status()

    def _forget_files(self) -> None:
        self._files.pop("specification", None)
        self._papers, self._waiting, self._others, self._out = [], {}, [], None
        self._survey_file = self._survey = None
        self._paper_of, self._aside = {}, {}

    def pick(self, kind: str) -> dict:
        if kind in KINDS and self._phase != "working":
            chosen = self._ask(kind)
            if chosen and kind == "files":
                self._take([Path(p) for p in chosen])
            elif chosen and kind == "pictures":
                self._hand.take([Path(p) for p in chosen])
            elif chosen and kind == "sheets":
                self._sheets.take([Path(p) for p in chosen])
            elif chosen and kind == "lectures":
                self._exam.take([Path(p) for p in chosen])
            elif chosen and kind == "own":
                self._own.take(Path(chosen), self._outline())
            elif chosen and kind == "earlier":
                self._own.earlier([Path(p) for p in chosen])
            elif chosen and kind == "class":
                self._sheets.set_class(Path(chosen))
            elif chosen and kind == "papers":
                self._papers = [Path(p) for p in chosen]
            elif chosen and kind == "form":
                self._take_form(Path(chosen))
            elif chosen and kind == "grades":
                self._problems, self._notes = [], []
                self._take_marks(Path(chosen))
            elif chosen and kind == "section":
                self._problems, self._notes, self._made = [], [], []
                for path in chosen:
                    self._add_section(Path(path))
            elif chosen and kind == "course":
                self._waiting, self._others = {}, []
                self._open_course(Path(chosen))
            elif chosen:
                self._files[kind] = Path(chosen)
                if kind == "model":
                    self._halt()  # another one is not needed
                    self._remember(model=str(chosen))
            if chosen and kind in ("grades", "section", "students", "course", "files", "papers", "specification"):
                self._note()
        return self.status()

    def _take_form(self, path: Path) -> None:
        self._formwhy = ""
        try:
            check_form(path)
        except InputError as e:
            self._formwhy = "filled" if isinstance(e, Filled) else "wrong"
            return
        self._files["form"] = path
        self._remember(form=str(path))

    def form_drop(self) -> dict:
        """No official form from now on. The instructor's own copy stays where it is."""
        if self._phase != "working":
            self._files.pop("form", None)
            self._formwhy = ""
            self._remember(form="")
        return self.status()

    # --- Handwritten answers. Apart from the course: it needs no course file, and nothing in a course changes by it

    def hand_read(self) -> dict:
        with self._lock:
            if "model" in self._files and self._phase != "working" and not self._linking and not self._at_hand():
                self._end_talk()
                self._hand.read(self._files["model"])
        return self.status()

    def hand_paper(self, n: int) -> dict | None:
        return self._hand.paper(n)

    def hand_approve(self, n: int, text: str) -> str:
        if self._marker.progress:
            return "busy"
        before = next((p.text for p in self._hand.papers if p.id == n), None)
        why = self._hand.approve(n, text)
        if not why and self._marker.text_changed(n):
            self._hand.approve(n, before)
            return "locked"
        return why

    def hand_stop(self) -> dict:
        self._hand.stop()
        return self.status()

    def hand_clear(self) -> dict:
        if not self._at_hand():
            self._hand.clear()
            self._marker.clear()
        return self.status()

    def _at_hand(self) -> bool:
        """A model reads or marks handwritten answers now, or writes questions."""
        return bool(self._hand.progress or self._marker.progress or self._exam.progress or self._own.progress)

    # --- Marks for the approved texts. All of them answer one question

    def mark_key(self, question: str, answer: str, points: list, slides: str, without: bool) -> str:
        return self._marker.set_key(question, answer, points, slides, without is True)

    def _marks(self, work, *about) -> dict:
        with self._lock:
            if "model" in self._files and self._phase != "working" and not self._linking and not self._at_hand():
                self._end_talk()
                work(self._files["model"], *about)
        return self.status()

    def mark_suggest(self, question: str, answer: str, slides: str) -> dict:
        return self._marks(self._marker.suggest, question, answer, slides)

    def mark_start(self) -> dict:
        return self._marks(self._marker.start)

    def mark_paper(self, n: int) -> dict | None:
        return self._marker.paper(n)

    def mark_approve(self, n: int, marks: list) -> str:
        return self._marker.approve(n, marks)

    def mark_stop(self) -> dict:
        self._marker.stop()
        return self.status()

    def hand_get(self) -> dict:
        self._hand.get()
        return self.status()

    def hand_stop_getting(self) -> dict:
        self._hand.stop_getting()
        return self.status()

    # --- Bubble sheets. No model takes part, so they can be read while one works

    def sheet_make(self, questions: int, options: int, digits: int, language: str) -> str:
        """An empty sheet for the printer, in the folder the instructor chooses. Returns its name, or nothing."""
        try:
            form = Form(questions, options, digits, language)
        except (TypeError, ValueError):
            return ""
        folder = self._ask("folder")
        if not folder:
            return ""
        try:
            path = make(Path(folder), form)
        except OSError:
            return "locked"
        _open(path)
        return path.name

    def sheet_look(self, questions: int, options: int, digits: int, language: str) -> str:
        """The sheet as it will be printed, small."""
        try:
            return seen_as(Form(questions, options, digits, language))
        except (TypeError, ValueError):
            return ""

    def sheets_crop(self, n: int, question: int) -> dict | None:
        return self._sheets.crop(n, question)

    def sheets_paper(self, n: int) -> dict | None:
        return self._sheets.paper(n)

    def sheets_key(self, question: int, choice: int) -> str:
        return self._sheets.set_key(question, choice)

    def sheets_key_from(self, n: int) -> str:
        return self._sheets.key_from(n)

    def sheets_mark(self, text: str, question: int | None = None) -> str:
        return self._sheets.set_mark(text, question)

    def sheets_approve(self, n: int, number: str, answers: list) -> str:
        return self._sheets.approve(n, number, answers)

    def sheets_approve_clear(self) -> str:
        return self._sheets.approve_clear()

    def sheets_from_exam(self) -> str:
        """The right answers and marks of the exam that Mateen wrote."""
        return self._sheets.take_exam(self._exam.answers())

    def _grades(self, assessment: str) -> tuple:
        """What the marks of the approved sheets would change in the grade file."""
        papers = self._sheets.results()
        if self._sheets.progress or not papers:
            raise transfer.Cannot("sheets")
        path = self._checkable()
        if not path or not self._approved or self._phase == "working":
            raise transfer.Cannot("course")
        if "grades" not in self._files:
            raise transfer.Cannot("grades")
        course = load_course(path)
        items = transfer.columns(review.view(path)["questions"], assessment, list(self._sheets.marks))
        plans = [(p, items, transfer.plan(p, course, [i["item"] for i in items], papers)) for p in (self._files["grades"], *(s.path for s in self._sections))]
        return max(plans, key=lambda found: found[2].students)  # of the sections, the one that has these students

    def _ask_grades(self, work) -> dict:
        try:
            return work()
        except transfer.Cannot as e:
            return {"why": e.why, **({"questions": e.questions} if e.questions else {})}
        except InputError as e:
            return {"why": "file", "problems": e.problems}
        except OSError:
            return {"why": "locked"}

    def sheets_grades(self, assessment: str) -> dict:
        """What would be written, for the instructor to see. Nothing is changed."""

        def work() -> dict:
            with self._lock:
                self._shown = None
                path, items, plan = self._shown = self._grades(assessment)
                left = sum(p.state == "read" for p in self._sheets.papers)
                return {
                    "why": "", "file": path.name, "students": plan.students, "missing": plan.missing, "inactive": plan.inactive, "without": plan.without,
                    "changed": plan.changed, "left": left, "same": bool(plan.cells) and transfer.same(path, plan),
                    "items": [{"n": n, "item": i["item"], "text": i["text"], "mark": i["marks"]} for n, i in enumerate(items, 1)],
                }  # fmt: skip

        return self._ask_grades(work)

    def sheets_grades_save(self, assessment: str) -> dict:
        """Exactly what was shown, or nothing."""

        def work() -> dict:
            with self._lock:
                now = self._grades(assessment)
                if now != self._shown:
                    raise transfer.Cannot("changed")
                if not now[2].cells:
                    raise transfer.Cannot("nobody")
                transfer.write(now[0], now[2])
                self._shown = None
                return {"why": "", "file": now[0].name, "students": now[2].students}

        return self._ask_grades(work)

    def sheets_drop(self, n: int) -> str:
        return self._sheets.drop(n)

    def sheets_stop(self) -> dict:
        self._sheets.stop()
        return self.status()

    def sheets_clear(self) -> dict:
        self._sheets.clear()
        return self.status()

    # --- An exam from the lectures

    def exam_write(self, counts: dict) -> str:
        with self._lock:
            if "model" not in self._files:
                return "model"
            if self._phase == "working" or self._linking or self._at_hand():
                return "busy"
            self._end_talk()
            return self._exam.write(self._files["model"], counts)

    def exam_approve(self, n: int, question: str, options: list, right: int | None, answer: str, points: list, mark: str, outcome: str = "") -> str:
        return self._exam.approve(n, question, options, right, answer, points, mark, outcome)

    def exam_reopen(self, n: int) -> dict:
        self._exam.reopen(n)
        return self.status()

    def exam_drop(self, n: int) -> dict:
        self._exam.drop(n)
        return self.status()

    def exam_drop_file(self, name: str) -> dict:
        self._exam.drop_file(name)
        return self.status()

    def exam_save(self, digits: int, versions: bool = False) -> str:
        """In a new folder, inside the one the instructor chooses."""
        if why := self._exam.check(digits, versions is True):
            return why
        folder = self._ask("folder")
        return self._exam.save(Path(folder), digits, versions is True) if folder else "cancelled"

    def bank(self) -> list[dict]:
        """All of it. The page asks only when it changed."""
        return [e | {"mark": told(e["mark"])} for e in self._exam.bank.entries()]

    def bank_put(self, course: str) -> dict:
        return self._exam.to_bank(course)

    def bank_take(self, ids: list) -> dict:
        outline = self._outline()
        return self._exam.from_bank(ids, outline["course"] if outline else "") if _ids(ids) else {"why": "value"}

    def bank_drop(self, ids: list) -> str:
        if not _ids(ids):
            return "value"
        try:
            self._exam.bank.drop(ids)
        except OSError:
            return "locked"
        return ""

    def _outline(self) -> dict | None:
        """The outcomes and assessments of the open course file. Read again only when the file changed."""
        path = self._checkable()
        try:
            now = path and (path, stamp(path))
            if not now:
                return None
            if not self._outlined or self._outlined[0] != now:
                self._outlined = now, review.outline(path)
        except (InputError, OSError):
            return None
        return self._outlined[1]

    def exam_to_course(self, assessment: str) -> str:
        """The questions of the paper as it was made, in place of the rows of the assessment. The model proposes the outcomes left open."""
        rows, path = self._exam.rows(), self._checkable()
        if isinstance(rows, str):
            return rows
        if not path:
            return "course"
        if self._phase == "working" or self._linking or self._at_hand():
            return "busy"
        seen = self._edit(review.put_exam, assessment, rows)
        if not seen or seen["notice"]:
            return seen["notice"] if seen else "course"
        clos = [SimpleNamespace(code=c["code"], text=c["text"]) for c in seen["clos"] if c["code"] and c["text"]]
        open_ones = [Question(q["item"], assessment, None, q["text"], q["source"]) for q in seen["questions"] if q["source"].startswith(PAPER) and q["assessment"] == assessment and not q["outcome"]]
        with self._lock:
            if "model" in self._files and open_ones and clos and not self._at_hand():
                self._end_talk()
                self._begin_linking(path, self._files["model"], SimpleNamespace(clos=clos), open_ones, None)
        return ""

    def exam_stop(self) -> dict:
        self._exam.stop()
        return self.status()

    def exam_clear(self) -> dict:
        self._exam.clear()
        return self.status()

    # --- An exam that the instructor wrote

    def _own_status(self) -> dict:
        course = self._outline()
        self._own.again(course)  # it was edited in Word: the notes follow it
        return self._own.status(course)

    def own_assess(self, name: str) -> str:
        return self._own.assess(name, self._outline())

    def own_outcome(self, n: int, code: str) -> str:
        return self._own.outcome(n, code, self._outline())

    def own_link(self) -> str:
        """The model proposes the outcomes that nobody has chosen."""
        with self._lock:
            if "model" not in self._files:
                return "model"
            if self._phase == "working" or self._linking or self._at_hand():
                return "busy"
            self._end_talk()
            self._own.link(self._files["model"], self._outline())
            return ""

    def own_stop(self) -> dict:
        self._own.stop()
        return self.status()

    def own_clear(self) -> dict:
        self._own.clear()
        return self.status()

    def own_earlier_clear(self) -> dict:
        self._own.earlier_clear()
        return self.status()

    # --- A newer Mateen, looked for only with the instructor's permission

    def _update_status(self) -> dict:
        able, answer = update.possible(), self._remembered().get("updates")
        return {
            "version": update.VERSION,
            "able": able,
            "installs": update.installs(),
            "ask": able and not isinstance(answer, bool),
            "on": able and answer is True,
            "new": self._offer.version if self._offer else "",
            "notes": self._offer.notes if self._offer else "",
            "done": self._setup.done if self._setup else 0,
            "all": self._offer.size if self._offer else 0,
            "state": "ready" if self._update_file else "getting" if self._setup else "",
            "trouble": self._update_trouble,
        }

    def _look_for_update(self) -> None:
        if self._memory:
            shutil.rmtree(self._memory.parent / "update", ignore_errors=True)  # the installer of this version
        if update.possible() and self._remembered().get("updates") is True:

            def look() -> None:
                offer = update.newest(update.VERSION)
                if self._remembered().get("updates") is True:
                    self._offer = offer

            threading.Thread(target=look, daemon=True).start()

    def look_for_updates(self, allowed: bool) -> dict:
        if not self._setup:
            self._remember(updates=allowed is True)
            self._offer = None
            self._look_for_update()
        return self.status()

    def update(self) -> dict:
        """Fetch the installer, then close: it needs Mateen out of the way. Everything the instructor did is saved already.

        On a Mac, open the page of the new version. The address is ours, never one that came with the offer."""
        if not update.installs():
            if self._offer:
                webbrowser.open(update.PAGE)
            return self.status()
        with self._lock:
            if self._offer and self._memory and not self._setup and not self._busy():
                offer, self._update_trouble = self._offer, ""
                self._setup = Fetch(self._memory.parent / "update", offer.url, f"Mateen-setup-{offer.version}.exe", offer.size, offer.sha256)
                threading.Thread(target=self._get_update, args=(self._setup,), daemon=True).start()
        return self.status()

    def _busy(self) -> bool:
        return self._phase == "working" or self._linking is not None or self._getting or self._hand.getting or self._at_hand() or self._sheets.progress is not None

    def _get_update(self, fetch: Fetch) -> None:
        try:
            path = fetch.run()
        except Exception as e:
            self._update_trouble = str(e) if isinstance(e, FetchError) else f"{type(e).__name__}: {e}"
            path = None
        with self._lock:
            if path and not self._busy():
                self._update_file = path
            else:  # work began meanwhile: the button is there again, and the file is on the disk
                self._setup = None
        if self._update_file:
            self._quit()

    def _start_update(self) -> None:
        if self._update_file and self._offer:
            update.start(self._update_file, self._offer)

    # --- The model file, from the internet. The first time it comes by itself

    def _new_fetch(self) -> Fetch:
        return Fetch((self._memory or _memory()).parent / "model")

    def _first_model(self) -> None:
        """The model comes by itself, unless there was one already or the instructor stopped it."""
        kept = self._remembered()
        if self._memory and "model" not in self._files and "model" not in kept and kept.get("fetch") is not False:
            self._begin_getting()
            self._alone = True

    def get_model(self) -> dict:
        self._remember(fetch=True)
        self._begin_getting()
        return self.status()

    def _begin_getting(self) -> None:
        with self._lock:
            if not self._getting:
                self._fetch, self._trouble, self._getting = self._new_fetch(), "", True
                # It may be waiting for the network when the window closes. What came is on the disk already.
                threading.Thread(target=self._get, args=(self._fetch, self._files.get("model")), daemon=True).start()

    def _get(self, fetch: Fetch, before: Path | None) -> None:
        path, trouble = None, ""
        try:
            path = fetch.run()
        except FetchError as e:
            trouble = str(e)
        except Exception as e:
            trouble = f"{type(e).__name__}: {e}"
        with self._lock:
            if self._fetch is not fetch or fetch.stopped:
                return
            self._getting, self._trouble = False, trouble
            if path and self._files.get("model") == before:  # not if another was chosen meanwhile
                self._files["model"] = path
                self._remember(model=str(path))

    def stop_getting(self) -> dict:
        """What came is kept, for the button. It does not begin by itself again."""
        self._remember(fetch=False)
        self._halt()
        return self.status()

    def _halt(self) -> None:
        with self._lock:
            if self._getting:
                self._fetch.stop()
                self._getting = self._alone = False

    def _open_course(self, path: Path) -> None:
        self._survey_file = self._survey = None
        self._reset("files")
        self._new_course(path)
        if self._checkable():
            self._phase = "review"
        else:
            self.approve()

    def _take(self, paths: list[Path]) -> None:
        """Files chosen or dropped together: each goes to its place by what is in it."""
        if self._phase == "working":
            return
        self._notes, self._gradeswhy, self._made = [], "", []
        known = [(kind_of(p), p) for p in paths if not p.name.startswith("~$")]  # those are of Word and Excel themselves
        if course := next((p for kind, p in known if kind == "course"), None):
            self._waiting, self._others = {}, []
            self._open_course(course)
        kinds = [kind for kind, _ in known]
        marks = [p for kind, p in known if kind == ("grades" if "grades" in kinds else "students")]  # one for each section
        rest = marks[1:]
        for kind, path in known:
            self._aside.pop(path, None)
            if kind == "model":
                self._files["model"] = path
                self._remember(model=str(path))
            elif kind == "specification":
                self._files["specification"] = path
                self._papers = [p for p in self._papers if p != path]
            elif kind == "paper" and path not in self._papers:
                self._papers = [*self._papers, path]
            elif kind == "form":
                self._take_form(path)
            elif kind == "survey":
                self._survey_file, self._survey = path, None
            elif path in rest:
                continue
            elif kind in ("grades", "students", "drafts"):
                self._put(kind, path)
            elif kind in LEFT_OUT:
                self._aside[path] = kind
                self._notes.append(f"{path.name}: {LEFT_OUT[kind]}")
        if marks and not self._approved:
            self._others = rest
        elif rest:
            self._add_sections(rest)

    def _joined(self) -> str:
        """Which of the waiting files the other sections came with."""
        return "grades" if "grades" in self._waiting else "students"

    def _add_sections(self, paths: list[Path]) -> None:
        if "grades" in self._files:
            for path in paths:
                self._add_section(path)
        else:  # lists of names only: the first section has no marks yet
            self._notes += [f"{p.name}: this list has no marks for the questions. Make the grade file of the first section, then add this one as another section." for p in paths]

    def _add_section(self, path: Path) -> None:
        """The marks of another section. A list of the instructor's own becomes a new grade file, as for the first section."""
        if not self._approved or "grades" not in self._files:
            return
        if path.resolve() in {p.resolve() for p in (self._files["grades"], *(s.path for s in self._sections))}:
            self._notes.append(f"{path.name}: this file is here already.")
            return
        used = {self._section.casefold(), *(s.name.casefold() for s in self._sections)}
        name = following(self._sections[-1].name if self._sections else self._section) or str(len(self._sections) + 2)
        name = name if valid(name) else str(len(self._sections) + 2)
        while name.casefold() in used:
            name = following(name)
        try:
            if not (path.suffix.lower() in BOOKS and marks_sheet(sheet_names(path))):
                course = load_course(self._files["course"])
                students, notes = load_roster(path, course)
                made = new_file(self._files["course"].parent, f"grades-{re.sub(r'[^\w-]', '', name)}")
                write_template(made, course, students, arabic=True)
                self._notes += [n for n in notes if "no column is headed" not in n]
                if any(s.marks for s in students):
                    self._notes.append(f"{path.name}: its marks were copied to {made.name}. Compare some of its rows with your list.")
                else:
                    self._made.append(made.name)
                path = made
            self._sections.append(Section(name, path))
        except InputError as e:
            self._problems = [*self._problems, *e.problems]
        except OSError as e:
            self._problems = [*self._problems, f"Could not write the file: {e.strerror}"]

    def section_name(self, n: int, name: str) -> str:
        """Returns why it was not changed: value, twice, or nothing."""
        name = name.strip() if isinstance(name, str) else ""
        if type(n) is not int or not 0 <= n < len(self._sections) or not valid(name) or self._phase == "working":
            return "value"
        if name.casefold() in {self._section.casefold(), *(s.name.casefold() for i, s in enumerate(self._sections) if i != n)}:
            return "twice"
        self._sections[n] = Section(name, self._sections[n].path)
        return ""

    def section_drop(self, n: int) -> dict:
        """Out of the report. The file stays where it is."""
        if type(n) is int and 0 <= n < len(self._sections) and self._phase != "working":
            self._problems = []
            del self._sections[n]
        return self.status()

    def restart(self) -> dict:
        """The next course. The files of this one stay where they are."""
        if self._phase != "working":
            self._new_course(Path())
            self._files.pop("course", None)
            self._forget_files()
            self._reset("files")
        return self.status()

    def start(self) -> dict:
        with self._lock:
            if self.status()["ready"]:
                self._go(self._work)
        return self.status()

    def _go(self, work) -> None:
        self._reset("working")
        self._end_talk()
        self._stopped = False
        self._used = self._inputs()  # before they are read: a save in between makes the report old
        self._thread = threading.Thread(target=work, args=(self._files | {"more": tuple(self._sections)},))
        self._thread.start()

    def example(self) -> dict:
        """Open the invented course as if its files had just been read. Its marks and survey wait, as an instructor's own do."""
        with self._lock:
            if self._phase != "working":
                made = Example()
                self._forget_files()
                self._open_course(made.course)
                self._example, self._waiting, self._others, self._survey_file = made, {"grades": made.grades}, [], made.survey
        return self.status()

    def _leave_example(self) -> None:
        """What the instructor gave meanwhile stays. The files of the example go."""
        old, self._example = self._example, None
        if old:
            self._waiting = {k: p for k, p in self._waiting.items() if not old.has(p)}
            if old.has(self._survey_file):
                self._survey_file = self._survey = None
            if old.has(self._out):
                self._out = None
            self._course_files = [f for f in self._course_files if not old.has(f.folder)]
            old.close()

    def _new_course(self, path: Path) -> None:
        """Marks of another course can have the same item names, so nothing of the last course stays."""
        self._leave_example()
        self._stop_linking()
        for kind in ("grades", "drafts", "students"):
            self._files.pop(kind, None)
        self._files["course"], self._seen, self._approved = path, None, False
        self._kept = []
        self._last = None
        self._section, self._sections, self._made = "", [], []
        self._sources, self._told = (None, []), None
        self._undo, self._first, self._about = [], {}, None
        self._own.forget()

    # --- Reading the instructor's files, then checking what was read

    def read(self) -> dict:
        with self._lock:
            if "specification" in self._files and self._phase != "working" and not self._at_hand():
                self._approved = False
                self._stop_linking()
                self._go(self._read)
        return self.status()

    def _read(self, files: dict[str, Path]) -> None:
        phase = "failed"
        try:
            self._step = "read"
            self._begin_model(files)
            spec, questions = read_files(files["specification"], self._papers, self._paper_of)
            path = new_file(files["specification"].parent, "course")
            write_check(path, spec, questions, None)
            self._new_course(path)
            self._sources = files["specification"], list(self._papers)
            self._as_first(path)
            self._note()
            if "model" in files and questions and any(c.code for c in spec.clos) and not self._stopped:
                # Without a graphics card this takes minutes. The instructor checks the rest meanwhile.
                local, self._local = self._local, None
                self._begin_linking(path, files["model"], spec, questions, local)
            phase = "review"
        except InputError as e:
            self._problems = e.problems
        except Exception as e:
            self._problems.append(f"{type(e).__name__}: {e}")
        finally:
            self._end_model()
            self._phase = phase

    @staticmethod
    def _sign_of(question: dict) -> str:
        return shelf.sign(question["source"], question["text"])

    def _as_first(self, path: Path) -> None:
        """The outcomes as Mateen has them now, before the instructor changes any of them."""
        self._first |= {self._sign_of(q): q["outcome"] for q in review.view(path)["questions"] if q["outcome"] and self._sign_of(q) not in self._first}

    def _begin_linking(self, path: Path, model: Path, spec, questions: list, local: LocalModel | None) -> None:
        self._linking = run = {"progress": [0, len(questions)], "stopped": False, "local": local}
        self._linker = threading.Thread(target=self._link, args=(run, path, model, spec, questions))
        self._linker.start()

    def _begin_model(self, files: dict[str, Path]) -> None:
        """It loads while Mateen reads or writes the files. A model that cannot start says so where it is used."""
        if "model" in files and not self._stopped:
            local = LocalModel(files["model"], self._engine)
            try:
                local.begin()
            except EngineError:
                return
            self._local = local
            if self._stopped:  # asked to stop just before the model existed
                local.stop()

    def _end_model(self) -> None:
        local, self._local = self._local, None
        if local:
            local.__exit__()

    def talk(self, text: str) -> str:
        """The reply to one free message. Nothing is changed, kept or sent."""
        text = str(text)[:1000].strip()
        if known := chat.fixed(text):
            return known
        tongue = chat.asked_in(text)
        with self._talking:
            if self._quiet:
                self._quiet.cancel()
            if self._phase == "working" or self._linking or self._at_hand():
                return chat.BUSY[tongue]
            if "model" not in self._files:
                return chat.NO_MODEL[tongue]
            try:
                if not self._talker:
                    self._talker = local = LocalModel(self._files["model"], self._engine)
                    if self._phase == "working":  # it began just now, and saw no model to end
                        raise EngineError("Mateen is working.")
                    local.__enter__()
                if chat.others(text) and self._ideas_for and self._ideas_for[1] is self._results:
                    text = self._ideas_for[0]
                reply = chat.talk(text, self._results, self._talker, self._asked)
                if reply.endswith(tuple(chat.CHOICE_IS_YOURS.values())):
                    self._asked += 1
                    self._ideas_for = text, self._results
            except (EngineError, OSError):
                local, self._talker = self._talker, None
                if local:
                    local.__exit__()
                return (chat.BUSY if self._phase == "working" else chat.TROUBLE)[tongue]
            self._quiet = threading.Timer(QUIET, self._end_talk)
            self._quiet.daemon = True
            self._quiet.start()
            return reply

    def _end_talk(self) -> None:
        if local := self._talker:
            local.stop()  # whoever waits for an answer is told at once
        with self._talking:
            local, self._talker = self._talker, None
            if local:
                local.__exit__()

    def site(self) -> None:
        """The programmer's site, in the browser. Only this address: the page cannot ask for another."""
        webbrowser.open(chat.SITE)

    def tour_seen(self) -> None:
        """Taken or refused: it is not offered again. The page can still show it."""
        self._tour = False
        self._remember(tour=True)

    def rate(self, stars: int, text: str) -> str:
        """Open the form of the project with the rating written in it. The instructor sends it there, or does not. Returns why not.

        It holds the stars, the words and the version, and nothing about the course or this computer.
        """
        if type(stars) is not int or not 1 <= stars <= 5:
            return "stars"
        text = str(text or "").strip()
        if len(text) > COMMENT:
            return "long"
        if re.search(r"\d{6}", re.sub(r"[\s\-]", "", text)) or "@" in text:  # a student's number or an address. Those stay on this computer
            return "private"
        said = {"usp": "pp_url", STARS: stars, WORDS: text, MADE: update.VERSION}
        if not webbrowser.open(f"{RATINGS}?{urlencode(said)}"):
            return "browser"
        self.rate_later()
        return ""

    def rate_later(self) -> None:
        """Rated or refused: it is not asked again. The page can still show it."""
        self._rate = False
        self._remember(rated=True)

    def _link(self, run: dict, path: Path, model: Path, spec, questions) -> None:
        linked, left, trouble = list(questions), list(range(len(questions))), ""

        def done(n: int) -> None:
            run["progress"] = [len(questions) - len(left) + n, len(questions)]

        try:
            for _ in range(2):  # an engine that dies is started once more, for the questions that remain
                run["local"] = run["local"] or LocalModel(model, self._engine)
                if run["stopped"]:
                    run["local"].__exit__()
                    return
                asked = [questions[n] for n in left]
                try:
                    with run["local"] as local:
                        answers, rest, trouble = propose(asked, spec.clos, local.link, done), [], ""
                except Interrupted as e:
                    answers, rest, trouble = e.questions, e.left, str(e)
                    run["local"] = None
                if run["stopped"]:
                    return
                for n, answer in zip(left, answers, strict=True):
                    linked[n] = answer
                left = [left[n] for n in rest]
                if not left:
                    break
            if trouble:
                self._kept.append(trouble)
            found = [
                (q.source, q.text, new.outcome, new.note.removesuffix(q.note).strip())
                for q, new in zip(questions, linked, strict=True) if not q.outcome
            ]  # fmt: skip
            while not self._linked(run, path, found, {c.code: c.text for c in spec.clos}, model.name):
                time.sleep(EXCEL_WAIT)
        except EngineError as e:  # what was read is still useful
            if not run["stopped"]:
                self._kept.append(str(e))
        except Exception as e:
            self._kept.append(f"{type(e).__name__}: {e}")
        finally:
            if self._linking is run:
                self._linking = None

    def _linked(self, run: dict, path: Path, *found) -> bool:
        """Put the outcomes in the workbook. False: Excel has it open, so try again later."""
        with self._lock:
            if self._linking is not run:
                return True  # stopped, or another course is open
            if (path.parent / f"~${path.name}").exists():
                return False
            try:
                shown = self._seen == stamp(path)
                review.link(path, *found)
                self._undo = []  # going back over it would take the proposals away
                self._first |= {shelf.sign(source, text): outcome for source, text, outcome, _ in found[0] if outcome}
                if shown:  # the page has every change made in Excel, and no row has moved
                    self._seen = stamp(path)
            except OSError:
                return False
            self._linking = None
            return True

    def _stop_linking(self) -> None:
        run, self._linking = self._linking, None
        if run:
            run["stopped"] = True
            if local := run["local"]:
                local.stop()

    def _checkable(self) -> Path | None:
        course = self._files.get("course")
        return course if course and course.suffix.lower() == ".xlsx" else None

    def review(self) -> dict | None:
        """What the check workbook holds now."""
        return self._reviewed("")

    def _reviewed(self, notice: str) -> dict | None:
        path = self._checkable()
        if path is None:
            return None
        try:
            now = stamp(path)
            seen = review.view(path)
        except (InputError, OSError) as e:
            self._problems = e.problems if isinstance(e, InputError) else [f"{path.name}: the file cannot be opened."]
            return None
        self._seen = now
        for q in seen["questions"]:
            first = self._first.get(self._sign_of(q), "")
            q["first"] = first if q["outcome"] and first != q["outcome"] else ""
        self._note(seen)
        kept = self._remembered().get("course")
        blank = {f: v for f, v in kept.items() if not self._example and f in REPEATS and isinstance(v, str) and not seen["course"].get(f, {"value": v})["value"]} if isinstance(kept, dict) else {}
        return {**seen, "notice": notice, "usual": blank}

    def usual(self) -> dict | None:
        """Fill the facts that repeat as in the last course, where the instructor has not written another."""

        def work(path: Path) -> None:
            for field, value in blank.items():
                review.change(path, "course", 0, field, value)

        blank = (self.review() or {}).get("usual", {})
        return self._edit(work)

    def _remember_course(self) -> None:
        if self._memory and not self._example and (path := self._checkable()):
            course = review.view(path)["course"]
            self._remember(course={f: course[f]["value"] for f in REPEATS if course.get(f, {}).get("value")})

    def _edit(self, work, *args) -> dict | None:
        path, notice = self._checkable(), ""
        with self._lock:
            if path is None or self._phase == "working":
                return None
            try:
                if (path.parent / f"~${path.name}").exists():  # Excel has it open, and its next save would undo this one
                    notice = "locked"
                elif self._seen not in (None, stamp(path)):
                    notice = "changed"  # saved in Excel meanwhile: rows may have moved, so show it first
                    self._undo = []
                else:
                    before = path.read_bytes()
                    work(path, *args)
                    self._undo = self._undo[:-1] if work == self._put_back else [*self._undo, before][-UNDO:]
                    self._reset("review")  # an earlier report no longer matches; its files stay in their folder
                if notice != "locked":
                    self._approved = False
            except review.Refused:
                notice = "value"
            except InputError as e:
                self._problems = e.problems
                return None
            except OSError:
                notice = "locked"
            return self._reviewed(notice)

    def change(self, part: str, row: int, field: str, text: str) -> dict | None:
        return self._edit(review.change, part, row, field, text)

    def add(self, part: str, row: int | None = None) -> dict | None:
        return self._edit(review.add, part, row)

    def remove(self, part: str, row: int) -> dict | None:
        return self._edit(review.remove, part, row)

    def confirm(self, rows: list[int]) -> dict | None:
        return self._edit(review.confirm, rows)

    def settle(self, row: int, outcome: str) -> dict | None:
        """The outcome that the instructor chose, and the yes for it: one decision."""

        def work(path: Path) -> None:
            review.change(path, "questions", row, "outcome", outcome)
            review.confirm(path, [row])

        return self._edit(work)

    def targets(self, text: str) -> dict | None:
        """The same target for all the outcomes."""
        return self._edit(review.targets, text)

    def _put_back(self, path: Path) -> None:
        save_over(path, lambda made: made.write_bytes(self._undo[-1]) and None)

    def undo(self) -> dict | None:
        """The check as it was before the last change made here."""
        return self._edit(self._put_back) if self._undo else self._reviewed("")

    def cover_rest(self) -> dict | None:
        return self._edit(review.cover_rest)

    # --- The student survey. The page sees questions, counts and comments, never who answered

    def survey_take(self, given: bool = False) -> dict:
        """given: the file that came with the files of the course. Otherwise the instructor chooses one."""
        path = self._survey_file if given is True else None
        if path is None:
            if not (chosen := self._ask("survey")):
                return {"why": "cancelled"}
            path = Path(chosen)
        self._survey = None
        try:
            seen = read_survey(path)
        except InputError as e:
            return {"why": "few" if isinstance(e, TooFew) else "file"}
        self._survey, self._survey_file = seen, path
        return {"why": "", "file": path.name, "people": seen.people, "scale": seen.scale, "asks": seen.asks, "lines": [x.text for x in seen.lines], "comments": list(seen.comments)}

    def survey_text(self, scale: int | None, turned: bool, picked: list) -> dict:
        """The summary, for the instructor to read and change before it goes into the course file."""
        if not self._survey:
            return {"why": "file"}
        try:
            return {"why": "", "text": summary(self._survey, scale if type(scale) is int else None, turned is True, [n for n in picked if type(n) is int] if isinstance(picked, list) else [])}
        except ValueError as e:
            return {"why": str(e)}

    def last_take(self, sure: bool = False) -> dict:
        """The plan and the results in the report of the last offering. sure: it is of another course, and the instructor says yes."""
        if sure is not True:
            self._last = None
            if not self._checkable() or self._phase == "working" or not (chosen := self._ask("last")):
                return {"why": "cancelled"}
            try:
                self._last = read_last(Path(chosen))
            except InputError:
                return {"why": "file"}
            course = review.view(self._checkable())["course"]

            def alike(field: str, other: str) -> bool:
                return "".join(re.findall(r"\w", course[field]["value"].casefold())) == "".join(re.findall(r"\w", other.casefold()))

            if self._last.year and alike("academic_year", self._last.year) and alike("semester", self._last.semester):
                self._last = None
                return {"why": "same"}
            if not alike("code", self._last.code):
                return {"why": "other", "course": f"{self._last.code} {self._last.title}".strip()}
        if not (last := self._last):
            return {"why": "cancelled"}
        added = []
        seen = self._edit(lambda path: added.append(review.put_last(path, last)))
        if not added:
            return {"why": (seen or {}).get("notice") or "file"}
        self._last = None
        return {"why": "", "actions": added[0], "outcomes": len(last.results)}

    def last_drop(self) -> str:
        """No comparison. The actions stay: each has its own button."""
        return (self._edit(review.put_last, None) or {"notice": "file"})["notice"]

    def approve(self) -> dict:
        """Mateen's own checks on the course file. The instructor's yes is already in it."""
        if "course" in self._files and self._phase != "working":
            self._problems, self._approved = [], False
            try:
                self._section = load_course(self._files["course"]).section
                self._approved = True
                self._stop_linking()  # every question has its outcome
                self._remember_course()
            except InputError as e:
                self._problems = e.problems
            if self._approved:
                waiting, self._waiting = self._waiting, {}
                for kind in ("drafts", "students", "grades"):
                    if kind in waiting:
                        self._put(kind, waiting[kind])
                others, self._others = self._others, []
                if others:
                    self._add_sections(others)
            self._note()
        return self.status()

    def _put(self, kind: str, path: Path) -> None:
        """A file that needs the course file: now, or when that is approved."""
        if not self._approved:
            self._waiting[kind] = path
        elif kind == "drafts":
            self._files["drafts"] = path
        else:
            self._take_marks(path)

    def _take_marks(self, path: Path) -> None:
        """The grade file that Mateen made, or a list of the instructor's own, whose marks go into a new one."""
        self._gradeswhy = ""
        if not self._approved or path.suffix.lower() in BOOKS and marks_sheet(sheet_names(path)):
            self._files["grades"] = path
            return
        try:
            course = load_course(self._files["course"])
            students, notes = load_roster(path, course)
            if any(s.marks for s in students):
                made = self._write_grades(course, students, notes)
                self._notes.append(f"{path.name}: its marks were copied to {made.name}. Compare some of its rows with your list.")
            else:
                self._files["students"], self._gradeswhy = path, "list"
        except InputError as e:
            self._problems = [*self._problems, *e.problems]
        except OSError as e:
            self._problems = [*self._problems, f"Could not write the file: {e.strerror}"]

    def _write_grades(self, course: Course, students: list[Listed], notes: list[str]) -> Path:
        path = new_file(self._files["course"].parent, "grades")
        write_template(path, course, students, arabic=True)
        self._files["grades"] = path
        self._notes += [n for n in notes if "no column is headed" not in n]  # most lists hold names only
        return path

    def template(self) -> dict:
        """An empty grade file beside the course file, from the class list if one was chosen."""
        if self._approved and self._phase != "working":
            self._problems, self._notes = [], []
            try:
                course = load_course(self._files["course"])
                students, notes = load_roster(self._files["students"], course) if "students" in self._files else ([], [])
                self._write_grades(course, students, notes)
                self._note()
            except InputError as e:
                self._problems = e.problems
            except OSError as e:
                self._problems = [f"Could not write the file: {e.strerror}"]
        return self.status()

    def marks(self) -> list[dict]:
        """What stands in each grade file now, to compare before the work. Nothing is written."""
        if not self._approved or not {"course", "grades"} <= set(self._files) or self._phase == "working":
            return []
        try:
            course = load_course(self._files["course"])
            return [look(p, course) | self._wrong(p, course) for p in self._grade_files()]
        except (InputError, OSError):  # said when the work begins
            return []

    def _grade_files(self) -> list[Path]:
        return [self._files["grades"], *(s.path for s in self._sections)]

    @staticmethod
    def _wrong(path: Path, course: Course) -> dict:
        found = wrong(path, course)
        return {"cells": found["cells"][:TOLD], "wrong": len(found["cells"]), "rest": found["rest"], "fresh": found["fresh"]}

    def mend(self, n: int, fixes: dict) -> dict:
        """The instructor's corrections of the wrong cells of one grade file, written into it. bad: those that would still be wrong."""
        with self._lock:
            if not self._approved or "grades" not in self._files or self._phase == "working" or type(n) is not int or not 0 <= n <= len(self._sections) or not isinstance(fixes, dict):
                return {"why": "value"}
            try:
                done = mend(self._grade_files()[n], load_course(self._files["course"]), {str(k): str(v) for k, v in fixes.items()})
            except InputError:
                return {"why": "value"}
            except OSError:
                return {"why": "locked"}
            self._problems = []
            return {"why": "", **done}

    def sign(self, yes: bool) -> dict:
        """The instructor's yes on the figures and texts of the report. It is kept here, never written in the files."""
        with self._lock:
            self._outdated()
            self._signed = yes is True and self._phase == "done" and bool(self._outputs)
            self._note()
        return self.status()

    def cancel(self) -> dict:
        """Stops the model. A report that is already finished stays."""
        self._stopped = True
        self._stop_linking()
        if local := self._local:  # another thread may be done with it just now
            local.stop()
        return self.status()

    def open_file(self, name: str) -> None:
        """One of the files Mateen made, or the course and grade files in use. By name, never by place."""
        if name in self._outputs:
            _open(self._out / name)
        elif name == "answers" and self._hand.saved:
            _open(self._hand.saved)
        elif name == "marks" and self._marker.saved:
            _open(self._marker.saved)
        elif name == "sheets" and self._sheets.saved:
            _open(self._sheets.saved)
        elif (part := name.removeprefix("exam_")) != name and part in self._exam.saved:
            _open(self._exam.saved[part])
        elif name == "own" and self._own.path:
            _open(self._own.path)
        elif name in ("course", "grades") and name in self._files:
            _open(self._files[name])
        elif (n := name.removeprefix("section_")) != name and n.isdecimal() and int(n) < len(self._sections):
            _open(self._sections[int(n)].path)
        elif name == "coursefile" and self._course_file:
            _open(self._course_file.folder)
        elif (key := name.removeprefix("coursefile_")) in PLACES and key != name and self._course_file:
            place = self._course_file.folder / PLACES[key].folder
            place.mkdir(exist_ok=True)  # the instructor can put the file in by hand
            _open(place)

    # --- The course file: a folder with everything the college asks for

    @property
    def _course_file(self) -> CourseFile | None:
        """The one worked on last, while its folder is where it was."""
        self._course_files = [f for f in self._course_files if f.folder.is_dir()]
        return self._course_files[-1] if self._course_files else None

    def _keep_course_files(self) -> None:
        mine = [f.kept_as() for f in self._course_files if not (self._example and self._example.has(f.folder))]
        if mine or "coursefiles" in self._remembered():
            self._remember(coursefiles=mine)

    def _which(self) -> str:
        """The course of the report on the page. Not its section: another one can join later."""
        course = self._told[0]
        return " | ".join((course.code, course.title, course.academic_year, course.semester))

    def course_file(self) -> dict:
        """What stands in the folder now."""
        with self._lock:
            return self._course_file_now("")

    def _course_file_now(self, why: str) -> dict:
        self._outdated()
        ready, held = bool(self._told and self._outputs), self._course_file
        try:
            rows = held.look() if held else []
        except OSError:  # taken away while it was read
            held, rows = None, []
        if held:
            self._keep_course_files()
        return {
            "why": why,
            "ready": ready,  # there is a report to make it of
            "mine": bool(ready and held and held.course == self._which()),
            "title": self._told[0].title if ready else "",
            "of": held.title if held else "",
            "folder": held.folder.name if held else "",
            "beside": held.folder.parent.name if held else "",
            "kept": held.kept if held else [],
            "rows": rows,
        }

    def _question_texts(self) -> set[str]:
        path = self._checkable()
        try:
            return {q["text"] for q in review.view(path)["questions"]} if path else set()
        except (InputError, OSError):
            return set()

    def _own_exam(self) -> dict[str, Path]:
        """The exam that Mateen made, when it is of this course: all its questions stand in the course file."""
        rows = self._exam.rows() if self._exam.saved else ""
        if isinstance(rows, str) or not rows or not {r["text"] for r in rows} <= self._question_texts():
            return {}
        return {k: p for k, p in self._exam.saved.items() if p.is_file()}

    def course_file_make(self) -> dict:
        """The folder with all that Mateen has for it, or the same folder with what is new."""
        with self._lock:
            self._outdated()
            if self._phase == "working" or not (self._told and self._outputs and self._out):
                return self._course_file_now("working" if self._phase == "working" else "report")
            (course, students, results), which = self._told, self._which()
            _ = self._course_file  # forgets those that are gone
            held = next((f for f in self._course_files if f.course == which), None)
            name = report_filename(course).removesuffix(".docx")
            tongue = "ar" if in_arabic(course) else "en"
            got = tuple(dict.fromkeys(g[0] for g, n in results.distribution.items() if n and g.rstrip("+") in tuple("ABCDF")))
            why = ""
            try:
                if held is None:
                    held = CourseFile.begin(self._files["grades"].parent, name, course.title, tongue, got, results.started, which)
                    self._course_files.append(held)
                self._course_files = [f for f in self._course_files if f is not held] + [held]
                held.name, held.tongue, held.grades, held.students, held.kept = name, tongue, got, results.started, []
                specification, papers = self._sources
                exam = self._own_exam()
                made = {k: self._out / n for n, k in self._outputs.items()}
                places = {
                    "specification": [specification] if specification else [],
                    "report": [made.get("form") or made["report"]],
                    "exams": [*papers, *(p for k, p in exam.items() if k in ("paper", "paperb", "sheet", "sheetb"))],
                    "answers": [p for k, p in exam.items() if k.startswith(("key", "sheetkey"))],
                    "measurement": [made["matrix"]],
                }
                for key, paths in places.items():
                    held.place(key, [copy_of(p, without_number(p.name) if key in ("report", "measurement") else "") for p in paths if p.is_file()])
                held.place("table", [specification_table(course)])
                held.place("results", [results_table(course, students)])
                held.place("survey", survey_text(course))
            except OSError:
                why = "locked"
            return self._course_file_now(why)

    def course_file_add(self, item: str, grade: str = "") -> dict:
        """Copies of the files that the instructor chooses. grade: of the students whose work it is."""
        if not (held := self._course_file):
            return self.course_file()
        chosen = self._ask("evidence")
        with self._lock:
            return self._course_file_now(held.add(item, [Path(p) for p in chosen], grade) if chosen else "")

    def course_file_skip(self, item: str, yes: bool) -> dict:
        """yes: the college does not ask for it."""
        with self._lock:
            held = self._course_file
            return self._course_file_now(held.skip(item, yes is True) if held else "")

    def _close(self) -> None:
        if self._setup:
            self._setup.stop()
        self._halt()
        self.cancel()
        self._end_talk()
        self._hand.close()
        self._marker.close()
        self._sheets.close()
        self._exam.close()
        self._own.stop()
        self._own.close()
        for thread in (self._thread, self._linker):
            if thread:
                thread.join()
        self._leave_example()

    def _work(self, files: dict[str, Path]) -> None:
        phase = "failed"
        try:
            self._step = "report"
            if "drafts" not in files:
                self._begin_model(files)
            course, students, results = load(files["course"], files["grades"], lambda text: None, files.get("more", ()))  # problems first, then the folder
            self._results = _told_results(course, students, results)
            self._out = _new_folder(files["grades"].parent, course)
            self._build(files, files.get("drafts"))
            self._told = course, students, results
            phase = "done"
            if "model" in files and "drafts" not in files and not self._stopped:
                self._step = "model"
                self._suggest(files)
        except InputError as e:
            self._problems = e.problems
        except EngineError as e:
            if not self._stopped:
                self._notes.append(str(e))
        except Exception as e:  # nothing else reaches the instructor once the window has no console
            lines = self._notes if self._outputs else self._problems
            lines.append(f"{type(e).__name__}: {e}")
        finally:
            self._end_model()
            if self._out and not self._outputs and self._out.is_dir() and not any(self._out.iterdir()):
                self._out.rmdir()
            self._said = list(self._notes)
            self._end(phase)

    def _build(self, files: dict[str, Path], drafts: Path | None) -> None:
        left: list[str] = []
        made = build(files["course"], files["grades"], self._out, drafts, self._notes.append, files.get("form"), left, files.get("more", ()), clear=True)
        kinds = [k for k in ENDS if k != "drafts" and (k != "form" or "form" in files)]
        self._outputs, self._left = {p.name: k for p, k in zip(made, kinds, strict=True)}, left

    # --- The model's suggestions, decided one by one, then the report with the accepted ones

    def suggestions(self) -> list[dict] | None:
        try:
            return view_drafts(self._drafts[0]) if self._drafts else None
        except Exception:  # moved, or damaged in Excel
            return None

    def decide(self, row: int, decision: str, text: str, actions: str, support: str) -> str:
        """Saved at once. Returns why it was not, as in a review."""
        with self._lock:
            if not self._drafts or self._phase == "working":
                return "value"
            path = self._drafts[0]
            try:
                if (path.parent / f"~${path.name}").exists():
                    return "locked"
                decide(path, row, decision, text, actions, support)
            except review.Refused:
                return "value"
            except OSError:
                return "locked"
        return ""

    def finish(self) -> dict:
        """The report again, with the accepted suggestions, in a folder of its own."""
        with self._lock:
            self._outdated()
            if self._drafts and self._phase == "done" and not self._at_hand():
                before = {k: getattr(self, k) for k in ("_outputs", "_results", "_drafts", "_out", "_left")}
                self._go(lambda files: self._finish(before))
        return self.status()

    def fill(self) -> dict:
        """The files again, with the official form that was given after the work."""
        with self._lock:
            self._outdated()
            if self._phase == "done" and self._told and "form" in self._files and not self._at_hand():
                before = {k: getattr(self, k) for k in ("_outputs", "_results", "_drafts", "_out", "_left")}
                self._go(lambda files: self._finish(before, files))
        return self.status()

    def _finish(self, before: dict, now: dict | None = None) -> None:
        """now: the files in use, for when there are no suggestions of this work."""
        drafts, files = before["_drafts"] or (now.get("drafts"), now)
        files = {k: p for k, p in files.items() if k != "form"} | {k: p for k, p in self._files.items() if k == "form"}  # it may be chosen after the work
        self._step, made = "report", None
        try:
            told = course, *_ = load(files["course"], files["grades"], lambda text: None, files.get("more", ()))
            self._out = made = _new_folder(files["grades"].parent, course)
            self._build(files, drafts)
            self._told = told
        except InputError as e:
            self._problems = e.problems
        except Exception as e:
            self._problems = [f"{type(e).__name__}: {e}"]
        finally:
            if self._problems and made and not any(made.iterdir()):
                made.rmdir()
            for name, value in before.items():
                if self._problems or name in ("_results", "_drafts"):
                    setattr(self, name, value)
            self._said = list(self._notes)
            self._end("done")

    def _suggest(self, files: dict[str, Path]) -> None:
        course, _, results = load(files["course"], files["grades"], lambda text: None, files.get("more", ()))
        if not self._local:
            self._local = LocalModel(files["model"], self._engine)
        if self._stopped:  # asked to stop just before the model existed
            return
        with self._local as local:
            rows, dropped = suggest(places(course, results), local.ask)
        self._local = None
        name = output_names(course, "form" in files, drafts=True)["drafts"]
        write_drafts(self._out / name, rows, fingerprint(course, results), files["model"].name)
        self._outputs = self._outputs | {name: "drafts"}
        self._drafts = self._out / name, files
        if dropped:
            self._notes.append(f"No usable suggestion for: {', '.join(dropped)}.")


def _ids(ids: object) -> bool:
    return isinstance(ids, list) and bool(ids) and all(type(n) is int for n in ids)


def _told_results(course: Course, students: list[Student], results: Results) -> list[dict]:
    """The outcomes for the page: shares and counts, no student."""
    old, close = {c.code: c for c in compare(course, results)}, close_calls(course, students)
    return [
        {"code": c["code"], "text": c["outcome"], "target": percent(r.clo.target, ""), "actual": percent(r.actual, ""), "met": r.met_target,
         "count": [r.achieved, r.counted],
         "close": {"student": near.student, "items": list(near.items)} if (near := close.get(c["code"])) else None,
         "items": [{"item": i.id, "share": _share(students, i.id, i.max)} for i in course.items if i.clo == c["code"]]}
        | _last(old.get(c["code"])) | _parts(course, students, n)
        for n, (c, r) in enumerate(zip(facts(course, results)["clos"], results.clos, strict=True))
    ]  # fmt: skip


def _share(students: list[Student], item: str, most: Fraction) -> str:
    """How much of the marks of one question the students got, together. Who was absent got nothing."""
    scores = [s.scores[item] for s in students if s.status == "active" and s.scores[item] not in (EXCUSED, NOT_CHOSEN)]
    return percent(sum((Fraction(0) if x == ABSENT else Fraction(x) for x in scores), Fraction(0)) / (most * len(scores)), "") if scores else ""


def _parts(course: Course, students: list[Student], n: int) -> dict:
    """How each section did in one outcome, when there are several."""
    names = list(dict.fromkeys(s.section for s in students))
    return {"sections": [[name, percent(evaluate(course, [s for s in students if s.section == name]).clos[n].actual, "")] for name in names]} if len(names) > 1 else {}


def _last(c: Change | None) -> dict:
    """How the outcome did last time, when there is a report of it."""
    return {} if c is None else {"last": {"before": percent(c.before, ""), "why": c.why, "points": None if c.points is None else round(float(c.points * 100), 1), "again": c.again}}


def _choose(window, kind: str) -> str | list[str] | None:
    """The file window of the system. What it returns fits what pick expects of the kind."""
    import webview

    if kind == "folder":
        return (window.create_file_dialog(webview.FileDialog.FOLDER) or (None,))[0]
    many = kind in MANY
    chosen = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=many, file_types=KINDS[kind])
    return (list(chosen) if many else chosen[0]) if chosen else None


def page() -> str:
    text = (HERE / "window.html").read_text(encoding="utf-8")
    for name in ("light", "dark"):
        image = b64encode((HERE / f"mark-{name}.png").read_bytes()).decode()
        text = text.replace(f"{{{{{name}}}}}", f"data:image/png;base64,{image}")
    return text


def _offline(arguments: str) -> str:
    """What Edge WebView2 is started with, so that it reaches no other computer. msOneAuthWAM: it would call Microsoft's sign-in by a way of its own."""
    features = [f for part in re.findall(r"--disable-features=(\S+)", arguments) for f in part.split(",")] + ["msOneAuthWAM"]
    rest = re.sub(r"\s*--disable-features=\S+", "", arguments).split()
    return " ".join([*rest, f"--disable-features={','.join(features)}", '--host-resolver-rules="MAP * ~NOTFOUND"', "--proxy-server=http://127.0.0.1:9",
                     "--disable-background-networking", "--disable-component-update", "--disable-domain-reliability", "--no-pings"])  # fmt: skip


def _stay_here() -> None:
    """Edge WebView2 draws the page on Windows, and by itself it calls Microsoft. The page needs no other computer.

    The arguments are given in code: from the environment they are not read when Mateen runs as an administrator."""
    from webview.platforms import edgechromium

    class Offline(edgechromium.EdgeChrome):
        def __init__(self, form, window, cache_dir):
            def added(_, event):  # after the library has set its own arguments, and before the page's program starts
                if made := getattr(event.Control, "CreationProperties", None):
                    made.AdditionalBrowserArguments = _offline(made.AdditionalBrowserArguments or "")

            form.ControlAdded += added
            super().__init__(form, window, cache_dir)

    edgechromium.EdgeChrome = Offline


def _show_running():
    """The installer looks for this name, and asks to close Mateen before it replaces or removes it. Kept until Mateen ends."""
    import ctypes

    return ctypes.windll.kernel32.CreateMutexW(None, False, "MateenIsOpen")


def main() -> None:
    if os.name == "nt":
        _show_running()  # before the slow imports: an installer may be looking
    import webview
    from webview.dom import DOMEventHandler

    if os.name == "nt":
        _stay_here()
    app = App(memory=None if "--self-test" in sys.argv and not {"--get", "--update"} & set(sys.argv) else _memory())
    window = webview.create_window(
        "متين", html=page(), js_api=app, width=1200, height=800, min_size=(760, 560),
        background_color="#0b211e",  # of the opening, so that no white window comes before it
        maximized=os.name == "nt",  # small or enlarged screens would cut off the stages on the right
    )  # fmt: skip

    app._ask = lambda kind: _choose(window, kind)
    app._quit = window.destroy
    app._look_for_update()
    if "--self-test" not in sys.argv:
        app._first_model()

    def drop(event: dict) -> None:
        """Files dropped on the window. The page learns their names only."""
        found = [f.get("pywebviewFullPath") for f in (event.get("dataTransfer") or {}).get("files") or []]
        stage = window.evaluate_js("stage") if any(found) else ""
        if stage in ("home", "files", "setup", "work", "hand", "bubbles", "exam"):
            {"hand": app._hand.take, "bubbles": app._sheets.take, "exam": app._exam.take}.get(stage, app._take)([Path(p) for p in found if p])
            window.evaluate_js("dropped(); 0")

    def listen() -> None:
        window.dom.document.events.drop += DOMEventHandler(drop, prevent_default=True)

    window.events.loaded += listen
    test = None
    if "--self-test" in sys.argv:
        from .selftest import run

        test = run
    try:
        webview.start(test, (app, window) if test else None)
    finally:
        app._close()
    app._start_update()


if __name__ == "__main__":
    main()
