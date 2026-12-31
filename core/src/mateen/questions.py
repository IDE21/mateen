"""An exam from the files of the lectures: read them, have questions written, and make the paper from what the instructor approves.

What the page is given: names, texts and ids, never places. The questions themselves: writer.py.
"""

import json
import random
import re
import shutil
import threading
import zipfile
from collections.abc import Callable
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields, replace
from datetime import date
from difflib import SequenceMatcher
from fractions import Fraction
from functools import partial
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph
from lxml import etree

from .bank import Bank, same
from .bubbles import CODES, Form, print_sheet
from .check import PAPER
from .engine import SLOTS, EngineError, LocalModel
from .files import TooLarge, check_size, new_file, save_new, save_own
from .intake import _blocks, _open, _rows, _text
from .marking import number as as_mark
from .marking import told
from .model import InputError
from .report import _right_to_left
from .versions import Versions, second
from .writer import SOLVES, TRIES, Refused, Writer, Written, bullets, explained, flat, kinds, language, numbers, passages, sentences

KINDS = {".docx", ".pdf", ".pptx"}
MOST = 60  # questions of one exam
MOST_FILES = 30
ORDER = ("choice", "judge", "essay", "problem")  # what a bubble sheet can hold comes first
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
WORDS = {
    "en": {
        "exam": "Exam", "key": "Model answers", "name": "Name", "number": "University number", "total": "Total", "mark": "mark", "marks": "marks",
        "question": "Question", "answer": "Answer", "from": "From", "true": "True", "false": "False", "right": "Correct", "letters": "ABCD",
        "choice": "Choose the correct answer", "judge": "True or false", "essay": "Essay questions", "problem": "Problems",
    },
    "ar": {
        "exam": "الاختبار", "key": "نموذج الإجابة", "name": "الاسم", "number": "الرقم الجامعي", "total": "المجموع", "mark": "درجة", "marks": "درجات",
        "question": "السؤال", "answer": "الإجابة", "from": "المصدر", "true": "صح", "false": "خطأ", "right": "الصواب", "letters": "أبجد",
        "choice": "اختر الإجابة الصحيحة", "judge": "صح أو خطأ", "essay": "أسئلة مقالية", "problem": "مسائل",
    },
}  # fmt: skip


# options that name the others by their place, or speak of all of them
OTHERS = re.compile(r"\b(all|none|any|both|neither|most) of (the|these|them|those)\b|\b(above|below)\b|\b[a-d] (and|or|&) [a-d]\b|\bما (سبق|ذكر)\b|مما (سبق|ذكر)|(?<!\w)[أابجد] ?(و|أو) ?[أابجد](?!\w)", re.IGNORECASE)


def _speaks_of_others(options: list[str]) -> bool:
    return any(OTHERS.search(o) for o in options)


def _slides(path: Path) -> list[tuple[str, str]]:
    """The text of each slide, in the order they are shown. Notes are the lecturer's own and are left out."""
    safe = etree.XMLParser(resolve_entities=False, no_network=True)
    with zipfile.ZipFile(path) as z:
        links = {r.get("Id"): r.get("Target") for r in etree.fromstring(z.read("ppt/_rels/presentation.xml.rels"), safe)}
        found = []
        shown = [e.get(f"{R}id") for e in etree.fromstring(z.read("ppt/presentation.xml"), safe).iter("{*}sldId")]
        for n, link in enumerate(shown, 1):
            slide = etree.fromstring(z.read("ppt/" + links[link].removeprefix("/ppt/")), safe)
            if slide.get("show") == "0":
                continue
            lines = ["".join(t.text or "" for t in p.iter(f"{A}t")) for p in slide.iter(f"{A}p")]
            found.append((f"{path.name}, slide {n}", "\n".join(line for line in lines if line.strip())))
    return found


PLAN = re.compile(  # slides that say what the lecture holds, or whom it leans on
    r"(?:lecture |course |today'?s )?(?:outline|agenda|contents|table of contents|references|further reading|learning (?:objectives|outcomes)|objectives|questions|thank you|thanks)"
    r"|(?:محاور|عناصر|اهداف|محتويات|خط[هة]) (?:ال)?(?:محاضر[هة]|درس|عرض)|المحاور|المحتويات|المراجع|مخرجات التعلم|شكرا.{0,30}|الاسئل[هة]"
)


def _titled(text: str) -> str:
    """The title of a slide in front of each of its bullets: "Preemptive" alone says nothing."""
    title, *lines = [" ".join(line.split()) for line in text.split("\n") if line.strip()] or [""]
    name = title.rstrip(" :.")
    if not lines or not name or len(name.split()) > 8:
        return text
    return "\n".join([title, *(line if line[-1] in ".!?؟" or f"{flat(line)} ".startswith(f"{flat(name)} ") else f"{name}: {line}" for line in lines)])


def outlined(pieces: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Slides, also those printed to PDF, with the title of each in front of its bullets and without the slides that only list or thank."""
    pages: list[tuple[str, list[str]]] = []
    for place, text in pieces:
        if not pages or pages[-1][0] != place:
            pages.append((place, []))
        pages[-1][1].extend(line for line in text.split("\n") if line.strip())
    shown = all(", slide " in place for place, _ in pages)
    if not shown:
        lines = [line.strip() for _, page in pages for line in page if not line.strip().isdigit()]
        if not all(", page " in place for place, _ in pages) or sum(line[-1] in ".!?؟" or len(line) > 110 for line in lines) * 5 > len(lines):
            return pieces  # a text, not slides
        pages = [(place, [line for line in page if not line.strip().isdigit()]) for place, page in pages]
    if len(pages) > 2 and len(pages[0][1]) <= 4 and all(len(line.split()) <= 6 for line in pages[0][1]):
        del pages[0]  # the name of the course and of the lecturer
    kept = [(place, page) for place, page in pages if page and not PLAN.fullmatch(flat(page[0]))]
    return [(place, _titled("\n".join(page))) for place, page in kept or pages if page]


def lecture(path: Path) -> list[tuple[str, str]]:
    """(place, text) of what a file says. InputError: it cannot be read."""
    if path.suffix.lower() == ".pptx":
        try:
            check_size(path)
            return outlined([(place, text) for place, text in _slides(path) if text])
        except TooLarge:
            raise InputError([f"{path.name}: the file is too large."]) from None
        except Exception:  # damaged files raise many types
            raise InputError([f"{path.name}: the file cannot be opened as a PowerPoint file."]) from None
    found = []
    for kind, block in _blocks(_open(path).element.body):
        page = block.get("page")
        text = "\n".join(" | ".join(dict.fromkeys(row)) for row in _rows(block)) if kind == "tbl" else _text(block)
        if text.strip():
            found.append((f"{path.name}, page {page}" if page else path.name, text.strip()))
    return outlined(found) if found else found


@dataclass
class Item:
    id: int
    kind: str
    question: str
    options: list[str]
    right: int | None  # the place of the right option
    answer: str
    points: list[str]
    mark: Fraction
    source: str
    place: str
    deep: bool = False  # it asks for use or analysis
    approved: bool = False
    outcome: str = ""  # its code in the course file

    def printed(self) -> tuple:
        """What the students and the key show of it."""
        return self.id, self.kind, self.question, self.options, self.right, self.answer, self.points, self.mark


def _item(n: int, w: Written) -> Item:
    mark = Fraction(len(w.points) if w.kind == "essay" else 2 if w.kind == "problem" else 1)
    return Item(n, w.kind, w.question, w.options, w.options.index(w.answer) if w.options else None, "" if w.options else w.answer, w.points, mark, w.source, w.place, w.deep)


def _listed(fact: tuple[str, str, str]) -> bool:
    """False, so first, for a bullet that is a name with what it is: the best subject of a situation."""
    about, passage, _ = fact
    return _explained(fact) and not any(about.startswith(f"{title}: {name}: ") for title, names in kinds(passage).items() for name in names)


def _explained(fact: tuple[str, str, str]) -> bool:
    """False, so first, for a bullet with neighbours of its own kind: the best subject of a comparison."""
    about, passage, _ = fact
    return not any(about == f"{title}: {name}: {said}" for title, pairs in explained(passage).items() for name, said in pairs)


def _one_fact(one: str, two: str) -> bool:
    return set(flat(one).split()) - {"a", "an", "the"} == set(flat(two).split()) - {"a", "an", "the"}


def _alike(one: "Item", two: Written) -> bool:
    """One problem in other words, or with one of its numbers changed."""
    asked, again = numbers(one.question), numbers(two.question)
    words, others = (re.sub(r"\d+", "", flat(x.question)).split() for x in (one, two))
    value, other = (x.answer.rpartition("=")[2].split()[:1] for x in (one, two))
    if value == other and SequenceMatcher(None, words, others, False).ratio() > 0.8:
        return True  # the same story with the same answer at its end
    return numbers(one.answer) == numbers(two.answer) or len(asked) == len(again) > 1 and len(asked - again) < 2


class Exam:
    def __init__(self, engine: str, kept: Path | None = None):
        self.engine, self.kept = engine, kept  # kept: where the questions stay when Mateen closes
        self.restored = self.unkept = False
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._local: LocalModel | None = None
        self._stopped = False
        self._next = 1
        self.progress: list[int] | None = None
        self.bank = Bank(kept.with_name("bank.json") if kept else None)
        self.versions = Versions(kept.with_name("versions.json") if kept else None)
        self._empty()
        self._restore()

    def _empty(self) -> None:
        self.files: list[tuple[str, list[tuple[str, str]]]] = []
        self._folders: dict[str, Path] = {}  # of the lectures: students may see into them
        self.troubles: list[str] = []
        self.items: list[Item] = []
        self.trouble = ""
        self.short = 0  # asked for and not offered
        self.saved: dict[str, Path] = {}
        self.printed: list[Item] = []  # the questions as they were when the files were made
        self._near = False
        self._turn = 0  # of the problems
        self._pairs: set[tuple[str, ...]] = set()  # what was compared already
        self._used: set[str] = set()  # sentences that were asked about, so that a second round asks about others

    def status(self) -> dict:
        with self._lock:
            return {
                "files": [name for name, _ in self.files],
                "parts": {name: len(pieces) for name, pieces in self.files},  # slides or pages
                "troubles": self.troubles,
                "items": [self._told(i) for i in sorted(self.items, key=_order)],
                "progress": self.progress,
                "trouble": self.trouble,
                "short": self.short,
                "saved": {name: path.name for name, path in self.saved.items()},
                "folder": next((path.parent.name for path in self.saved.values()), ""),
                "near": self._near,  # the folder is among the lectures
                "restored": self.restored,
                "unkept": self.unkept,
                "stale": self._stale(),
                "outcomes": self._outcomes(),
                "bank": {"size": len(self.bank), "turn": self.bank.turn},
                "bubbles": sum(i.approved and i.kind in ("choice", "true", "false") for i in self.items),
                "two": sum(i.approved and i.kind in ("choice", "true", "false") for i in self.items) > 1,
            }

    def _outcomes(self) -> dict[str, list]:
        """How many approved questions each outcome has, and their marks. "" is for those without one."""
        kept = [i for i in self.items if i.approved]
        return {code: [len(mine), told(sum((i.mark for i in mine), Fraction(0)))] for code in sorted({i.outcome for i in kept}) for mine in [[i for i in kept if i.outcome == code]]}

    @staticmethod
    def _told(i: Item) -> dict:
        return {"id": i.id, "kind": i.kind, "question": i.question, "options": i.options, "right": i.right, "answer": i.answer,
                "points": i.points, "mark": told(i.mark), "source": i.source, "place": i.place, "deep": i.deep, "approved": i.approved, "outcome": i.outcome}  # fmt: skip

    # --- Kept on this computer until the next exam. The lectures are not

    def _keep(self) -> None:
        if not self.kept:
            return
        data = {
            "items": [asdict(i) for i in self.items], "printed": [asdict(i) for i in self.printed], "next": self._next, "turn": self._turn,
            "used": sorted(self._used), "pairs": sorted(map(list, self._pairs)), "near": self._near,
            "saved": {name: str(path) for name, path in self.saved.items()},
        }  # fmt: skip
        text = json.dumps(data, ensure_ascii=False, default=str)  # a mark becomes a text such as 5/2
        try:
            save_own(self.kept, lambda path: path.write_text(text, encoding="utf-8"))
            self.unkept = False
        except OSError:
            self.unkept = True

    def _restore(self) -> None:
        if not self.kept or not self.kept.exists():
            return
        try:
            data = json.loads(self.kept.read_text(encoding="utf-8"))
            items, printed = ([_again(i) for i in data[part]] for part in ("items", "printed"))
            used, pairs = set(data["used"]), {tuple(p) for p in data["pairs"]}
            saved = {name: Path(path) for name, path in data["saved"].items() if Path(path).is_file()}
            following, turn, near = int(data["next"]), int(data["turn"]), bool(data["near"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError, ZeroDivisionError):
            try:
                self.kept.replace(self.kept.with_name("exam-damaged.json"))
            except OSError:
                pass
            return
        self.items, self.printed, self._used, self._pairs, self.saved = items, printed, used, pairs, saved
        self._next, self._turn, self._near, self.restored = following, turn, near, bool(items)

    def take(self, paths: list[Path]) -> None:
        with self._lock:
            if self.progress:
                return
            self.troubles = []
            for path in paths:
                if path.suffix.lower() not in KINDS:
                    self.troubles.append(f"{path.name}: this is not a Word, PowerPoint or PDF file, so it was left out.")
                    continue
                if len(self.files) >= MOST_FILES or path.name in [name for name, _ in self.files]:
                    continue
                try:
                    pieces = lecture(path)
                except InputError as e:
                    self.troubles += e.problems
                    continue
                if any(sentences(text) for _, text in pieces):
                    self.files.append((path.name, pieces))
                    self._folders[path.name] = path.parent
                else:
                    self.troubles.append(f"{path.name}: it has no text that can be read.")

    def drop_file(self, name: str) -> None:
        with self._lock:
            if not self.progress:
                self.files = [f for f in self.files if f[0] != name]
                self._folders.pop(name, None)

    # --- The model at work

    def write(self, model: Path, counts: dict) -> str:
        """counts: how many of each kind. True and false are one kind for the page: "judge"."""
        try:
            wanted = {kind: int(counts.get(kind) or 0) for kind in (*ORDER, "case", "compare")}
        except (TypeError, ValueError, AttributeError):
            return "value"
        if min(wanted.values()) < 0 or not 0 < sum(wanted.values()) <= MOST - len(self.items):
            return "value"
        # The kinds that few lines fit choose first.
        kinds = [k for k in ("compare", "case", "choice", "essay", "problem") for _ in range(wanted[k])] + [("true", "false")[n % 2] for n in range(wanted["judge"])]
        with self._lock:
            if self.progress:
                return "busy"
            if not self.files:
                return "files"
            self.progress, self.trouble, self.short, self._stopped = [0, len(kinds)], "", 0, False
            self._thread = threading.Thread(target=self._run, args=(model, kinds))
            self._thread.start()
        return ""

    def _facts(self) -> list[tuple[str, str, str]]:
        """(sentence, passage, place), one from each passage in turn, so the exam covers all the lectures."""
        chance = random.Random(len(self._used))
        rows = []
        for _, pieces in self.files:
            for place, text in passages(pieces):
                own = [s for s in dict.fromkeys(sentences(text)) if s not in self._used]
                at = [(p, " ".join(t.split())) for p, t in pieces]
                rows.append([(s, text, next((p for p, t in at if s in t), place)) for s in chance.sample(own, len(own))])
        return [row[n] for n in range(max(map(len, rows), default=0)) for row in rows if n < len(row)]

    def _run(self, model: Path, kinds: list[str]) -> None:
        facts, tried, asked = self._facts(), Counter(), threading.Lock()
        whole = [f for f in facts if len(bullets(f[1], f[0])[1]) > 1]  # an essay is about a slide, and takes no line from the others
        solving = [p for _, pieces in self.files for p in passages(pieces) if SOLVES.search(p[1].lower())]

        def fact(kind: str):
            with asked:
                if kind == "essay" and whole:
                    found = next((f for f in whole if not tried[kind, bullets(f[1], f[0])[0]]), None)
                    if found:
                        tried[kind, bullets(found[1], found[0])[0]] += 1
                        return found
                left = [f for f in facts if not tried[kind, f[0]]] or [f for f in facts if tried[kind, f[0]] == 1]  # a second look when no line is new
                found = min(left, key=_listed if kind == "case" else _explained, default=None) if kind in ("case", "compare") else next(iter(left), None)
                if found:
                    facts.remove(found)
                    tried[kind, found[0]] += 1
                return found

        def one(writer: Writer, kind: str) -> None:
            turn = 0
            while turn < TRIES.get(kind, 4):
                if self._stopped:
                    break
                if kind == "problem":  # about a way to calculate, not about one sentence
                    with asked:
                        self._turn += 1
                        found = ("", *reversed(solving[self._turn % len(solving)])) if solving else None
                else:
                    found = fact(kind)
                if not found:
                    break
                about, passage, place = found
                try:
                    made = writer.write(passage, kind, about, self._turn if kind == "problem" else turn + 1 + 20 * max(tried[kind, about] - 1, 0))
                    made.place = place
                    if self._add(made):
                        with self._lock:
                            self._used.add(about)
                            self._keep()
                        break
                    turn += 1
                except Refused as why:
                    turn += str(why) != "no idea with a name"  # nothing was written
                if about:  # another kind of question may fit it
                    with asked:
                        if found not in facts:
                            facts.append(found)
            with self._lock:
                self.progress = [self.progress[0] + 1, self.progress[1]]

        before = len(self.items)
        try:
            self._local = local = LocalModel(model, self.engine)
            if self._stopped:  # asked to stop just before the model existed
                return
            with local, ThreadPoolExecutor(SLOTS) as pool:
                tasks = [pool.submit(one, Writer(local), kind) for kind in kinds]
                try:
                    for task in tasks:
                        task.result()
                except BaseException:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise
        except EngineError as e:
            if not self._stopped:
                self.trouble = str(e)
        except Exception as e:  # there is no console to show it
            self.trouble = f"{type(e).__name__}: {e}"
        finally:
            if not self._stopped and not self.trouble:
                self.short = len(kinds) - (len(self.items) - before)
            self._local = self.progress = None

    def _add(self, w: Written) -> bool:
        """Not a second question with the same words or the same right option."""
        with self._lock:
            same = {flat(i.question) for i in self.items} | {flat(i.options[i.right]) for i in self.items if i.options}
            if flat(w.question) in same or w.options and len(flat(w.answer).split()) > 1 and flat(w.answer) in same:
                return False
            if w.kind == "problem" and any(i.kind == "problem" and _alike(i, w) for i in self.items):
                return False
            if w.kind in ("true", "false") and any(i.kind in ("true", "false") and _one_fact(i.answer or i.question, w.answer or w.question) for i in self.items):
                return False  # one of the two would tell the other
            if w.pair and w.pair in self._pairs:
                return False
            self._pairs.add(w.pair)
            self.items.append(_item(self._next, w))
            self._next += 1
        return True

    def stop(self) -> None:
        self._stopped = True
        if local := self._local:
            local.stop()

    def close(self) -> None:
        self.stop()
        if self._thread:
            self._thread.join()

    def clear(self) -> None:
        with self._lock:
            if not self.progress:
                self._empty()
                self.restored = self.unkept = False
                if self.kept:
                    try:
                        self.kept.unlink(missing_ok=True)
                    except OSError:
                        self._keep()  # empty at least

    # --- The instructor's word

    def approve(self, n: int, question: str, options: list, right: int | None, answer: str, points: list, mark: str, outcome: str = "") -> str:
        """The question as the instructor leaves it."""
        with self._lock:
            item = next((i for i in self.items if i.id == n), None)
            if not item or not isinstance(options, list) or not isinstance(points, list):
                return "value"
            question, answer = (" ".join(str(t or "").split()) for t in (question, answer))
            options, points = ([" ".join(str(t).split()) for t in part] for part in (options, points))
            points, worth = [p for p in points if p], as_mark(mark)
            if not isinstance(outcome, str) or len(outcome) > 40 or not question or not worth or max(map(len, (question, answer, *options, *points))) > 1000:
                return "value"
            if item.kind == "choice" and (len(options) != 4 or not all(options) or len(set(options)) < 4 or type(right) is not int or not 0 <= right < 4):
                return "options"
            if item.kind == "essay" and not points or item.kind == "problem" and not answer:
                return "answer"
            item.question, item.mark, item.approved, item.outcome = question, worth, True, outcome.strip()
            if item.kind == "choice":
                item.options, item.right = options, right
            else:
                item.answer, item.points = answer, points if item.kind == "essay" else []
            self._keep()
        return ""

    def reopen(self, n: int) -> None:
        with self._lock:
            for item in self.items:
                item.approved = item.approved and item.id != n
            self._keep()

    def drop(self, n: int) -> None:
        with self._lock:
            self.items = [i for i in self.items if i.id != n]
            self._keep()

    # --- The files

    def ready(self) -> list[Item]:
        """The approved ones, in the order of the paper."""
        return sorted((i for i in self.items if i.approved), key=_order)

    def check(self, digits: int = 0, versions: bool = False) -> str:
        """Why the files cannot be made, or nothing. digits: of the university number, for a bubble sheet and its key beside the paper."""
        with self._lock:
            if not self.ready():
                return "none"
            if versions and sum(_part(i) in ("choice", "judge") for i in self.ready()) < 2:
                return "value"
            return "value" if type(digits) is not int or digits and (not 7 <= digits <= 10 or not self.sheet(digits)) else ""

    def save(self, folder: Path, digits: int = 0, versions: bool = False) -> str:
        """The paper and the model answers, always in a new folder of their own that only this user can open: the answers are in it."""
        with self._lock:
            if why := self.check(digits, versions):
                return why
            items = self.ready()
            tongue = language(" ".join(i.question for i in items))
            sheet, others, tags, letters = self.sheet(digits) if digits else None, None, (0, 0), WORDS[tongue]["letters"]
            if versions:
                try:
                    others, tags = self._second(items, keep=bool(digits))
                except OSError:
                    return "locked"
            made_of = [("", "", items, tags[0])] if not others else [("", " A", items, tags[0]), ("b", " B", others, tags[1])]
            files = []
            for kind, title, write in (("paper", "Exam{}", _paper), ("key", "Exam{} answers", _key)):
                for name, letter, mine, _ in made_of:
                    said = f" ({letters[name == 'b']})" if letter else ""
                    files.append((kind + name, title.format(letter), ".docx", lambda path, write=write, mine=mine, said=said: write(path, mine, tongue, said)))
            if sheet:
                for kind, title in (("sheet", "Exam{} bubble sheet"), ("sheetkey", "Exam{} bubble sheet - right answers")):
                    for name, letter, mine, tag in made_of:
                        key = _answers([i for i in mine if _part(i) in ("choice", "judge")])[1] if kind == "sheetkey" else None
                        files.append((kind + name, title.format(letter), ".pdf", partial(print_sheet, replace(sheet[0], tag=tag), key=key)))
            made, own = {}, new_file(folder, "Mateen exam", "")
            try:
                own.mkdir(mode=0o700)
            except OSError:
                return "locked"
            try:
                for name, title, kind, write in files:
                    made[name] = own / f"{title}{kind}"
                    save_new(made[name], write)
            except OSError:
                shutil.rmtree(own, ignore_errors=True)  # made a moment ago, and half an exam helps nobody
                return "locked"
            self.saved, self.printed = made, [replace(i, options=list(i.options), points=list(i.points)) for i in items]
            self._near = any(own.resolve().is_relative_to(f.resolve()) for f in self._folders.values())
            self._keep()
            try:
                self.bank.use([asdict(i) for i in items], date.today())
            except OSError:
                pass  # the exam is made, and it is worth more than the day in the bank
        return ""

    def _second(self, items: list[Item], keep: bool) -> tuple[list[Item], tuple[int, int]]:
        """The questions of the second version, and the tags of the sheets of both. Only a bubble sheet needs its key kept."""
        some = [i for i in items if _part(i) in ("choice", "judge")]
        options, key = _answers(some)
        order, turned = second(key, [_part(i) for i in some], [_speaks_of_others(i.options) for i in some], options, random.Random())
        others = [some[n] if some[n].kind != "choice" else replace(some[n], options=[some[n].options[o] for o in t], right=t.index(some[n].right)) for n, t in zip(order, turned, strict=True)]
        code = self.versions.add(options, key, [i.mark for i in some], order, turned).code if keep else 0
        return [*others, *items[len(some):]], (code, code + CODES) if keep else (0, 0)

    # --- The bank

    def to_bank(self, course: str) -> dict:
        """The approved questions, for later exams."""
        with self._lock:
            items = self.ready()
            if not items:
                return {"why": "none"}
            if not isinstance(course, str) or not course.strip() or len(course) > 200:
                return {"why": "course"}
            try:
                paper = self.saved.get("paper")
                day = date.fromtimestamp(paper.stat().st_mtime) if paper and paper.is_file() else date.today()
                used = {same(asdict(i)): day for i in self.printed}
                added, changed = self.bank.put([_banked(i) for i in items], " ".join(course.split()), used)
            except ValueError:
                return {"why": "full"}
            except OSError:
                return {"why": "locked"}
            return {"why": "", "added": added, "changed": changed}

    def from_bank(self, ids: list[int], course: str) -> dict:
        """They were approved once, and the instructor picks each of them now. course: the open one, whose outcomes alone mean something here."""
        with self._lock:
            if self.progress:
                return {"why": "busy"}
            here = {same(asdict(i)) for i in self.items}
            chosen = [e for e in self.bank.entries() if e["id"] in ids]
            new = list({same(e): e for e in chosen if same(e) not in here}.values())
            if len(self.items) + len(new) > MOST:
                return {"why": "many"}
            for e in new:
                values = {f.name: e[f.name] for f in fields(Item) if f.name in e}
                own = bool(course) and e["course"] == course
                self.items.append(Item(**values | {"id": self._next, "approved": True, "outcome": e["outcome"] if own else ""}))
                self._next += 1
            if new:
                self._keep()
            return {"why": "", "added": len(new), "there": len(chosen) - len(new)}

    # --- What the course file and the bubble sheets take from the paper as it was made

    def _stale(self) -> bool:
        return bool(self.printed) and [i.printed() for i in self.printed] != [i.printed() for i in self.ready()]

    def rows(self) -> list[dict] | str:
        """The questions of the paper for the course file, or why not."""
        with self._lock:
            if not self.printed:
                return "unsaved"
            if self._stale():
                return "stale"
            outcomes, w = {i.id: i.outcome for i in self.items}, WORDS[language(" ".join(i.question for i in self.printed))]
            return [
                {"marks": i.mark, "text": "\n".join([i.question, *(_options(i, w) if i.kind == "choice" else [])]), "outcome": outcomes[i.id], "source": f"{PAPER} {n}"}
                for n, i in enumerate(self.printed, 1)
            ]

    def answers(self) -> tuple[int, list[int], list[Fraction]] | None:
        """Options, right answers and marks of the bubble sheet of the paper. The students answered that one."""
        with self._lock:
            items = [i for i in self.printed if _part(i) in ("choice", "judge")]
            return (*_answers(items), [i.mark for i in items]) if items else None

    def sheet(self, digits: int = 9) -> tuple[Form, list[int]] | None:
        """The bubble sheet of the approved questions, and its key."""
        items = [i for i in self.ready() if _part(i) in ("choice", "judge")]
        if not items:
            return None
        options, key = _answers(items)
        tongue = language(" ".join(i.question for i in items))
        return Form(len(items), options, digits, tongue), key


def _answers(items: list[Item]) -> tuple[int, list[int]]:
    return 4 if any(i.kind == "choice" for i in items) else 2, [i.right if i.kind == "choice" else int(i.kind == "false") for i in items]


def _banked(item: Item) -> dict:
    return {name: value for name, value in asdict(item).items() if name not in ("id", "approved")}


def _again(kept: dict) -> Item:
    """An item as it was kept. Raises when anything of it is not as it should be."""
    item = Item(**{f.name: kept[f.name] for f in fields(Item)} | {"mark": Fraction(kept["mark"])})
    texts = [item.question, item.answer, item.source, item.place, item.outcome, *item.options, *item.points]
    if type(item.id) is not int or not all(isinstance(t, str) for t in texts) or item.kind == "choice" and not (type(item.right) is int and 0 <= item.right < len(item.options)):
        raise ValueError
    _order(item)
    return item


def _part(item: Item) -> str:
    return "judge" if item.kind in ("true", "false") else item.kind


def _order(item: Item) -> tuple[int, float]:
    """The same on the page and on the paper, and with no pattern of true and false in it."""
    return ORDER.index(_part(item)), random.Random(item.id).random()


def _document(title: str, items: list[Item], w: dict, each: Callable) -> Document:
    doc = Document()
    doc.styles["Normal"].font.size = Pt(12)
    doc.add_heading(title, 0)
    part = ""
    for n, item in enumerate(items, 1):
        if _part(item) != part:
            part = _part(item)
            doc.add_heading(w[part], 1)
        line = doc.add_paragraph()
        line.paragraph_format.keep_with_next = True
        line.paragraph_format.space_before = Pt(10)
        line.add_run(f"{w['question']} {n}: ").bold = True
        line.add_run(f"{item.question} ({told(item.mark)} {w['mark' if item.mark == 1 else 'marks']})")
        each(doc, item)
    return doc


def _write(doc: Document, path: Path) -> None:
    for p in doc.element.body.iter("{*}p"):  # the choices of an Arabic paper begin with a letter and a dot
        Paragraph(p, doc).paragraph_format.space_after = Pt(4)
    _right_to_left(doc)
    doc.save(str(path))


def _ruled(p: Paragraph) -> None:
    """A line to write on, as wide as the page."""
    borders = OxmlElement("w:pBdr")
    for side in ("bottom", "between"):  # between: or Word draws one line for all of them
        line = OxmlElement(f"w:{side}")
        for name, value in (("val", "dotted"), ("sz", "6"), ("space", "1"), ("color", "808080")):
            line.set(qn(f"w:{name}"), value)
        borders.append(line)
    p._p.get_or_add_pPr().insert_element_before(borders, "w:shd", "w:tabs", "w:spacing", "w:ind", "w:jc", "w:rPr")


def _options(item: Item, w: dict) -> list[str]:
    return [f"{letter}. {text}" for letter, text in zip(w["letters"], item.options or (w["true"], w["false"]), strict=False)]


def _paper(path: Path, items: list[Item], tongue: str, version: str = "") -> None:
    w = WORDS[tongue]

    def each(doc, item):
        if _part(item) in ("choice", "judge"):
            for text in (options := _options(item, w)):
                doc.add_paragraph(text).paragraph_format.keep_with_next = text is not options[-1]
        else:
            for _ in range(3 + 2 * max(1, len(item.points))):
                _ruled(doc.add_paragraph())

    doc = _document(w["exam"] + version, items, w, each)
    first = doc.paragraphs[1]
    first.insert_paragraph_before(f"{w['name']}: {'.' * 45}    {w['number']}: {'.' * 25}")
    first.insert_paragraph_before(f"{w['total']}: {told(sum((i.mark for i in items), Fraction(0)))}")
    _write(doc, path)


def _key(path: Path, items: list[Item], tongue: str, version: str = "") -> None:
    w = WORDS[tongue]

    def each(doc, item):
        if _part(item) in ("choice", "judge"):
            lines = [_options(item, w)[item.right if item.kind == "choice" else int(item.kind == "false")]]
            lines += [f"{w['right']}: {item.answer}"] if item.kind == "false" and item.answer else []
        else:
            lines = item.points or [item.answer]
        for text in lines:
            doc.add_paragraph().add_run(f"{w['answer']}: {text}" if text is lines[0] and len(lines) == 1 else text).bold = item.kind in ("choice", "true", "false")
        if item.place:
            place = item.place if tongue == "en" else item.place.replace(", slide ", "، شريحة ").replace(", page ", "، صفحة ")
            doc.add_paragraph(f"{w['from']}: {place}").runs[0].font.size = Pt(9)

    _write(_document(w["key"] + version, items, w, each), path)
