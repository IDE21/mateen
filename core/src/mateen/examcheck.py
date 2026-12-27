"""Look over an exam that the instructor wrote, before it is printed.

Everything said here is found by rule in the paper itself, so that it can be checked by eye. The model only proposes which
outcome a question measures. Whether a question is right, and which answer is, stays with the instructor.
"""

import re
import threading
from collections import Counter
from collections.abc import Sequence
from difflib import SequenceMatcher
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

from .engine import EngineError, LocalModel
from .files import stamp
from .intake import (
    DIGITS, LEAD, MARKS, NAMED, PLAIN, Question, _assessment_in, _blocks, _child, _digits, _name, _open, _rows, _shown_text, _style,
    _text, _total, read_questions,
)  # fmt: skip
from .marking import told
from .model import InputError
from .office import BOOKS
from .propose import Interrupted, propose
from .questions import OTHERS

MOST_EARLIER = 10  # files
MUST = {"total", "cover", "nomarks", "marks", "skipped", "number", "answer", "marked", "option", "letter", "key", "strange", "split"}  # the rest is to look at
KINDS = (*sorted(MUST), "choose", "counted", "unread", "same", "close", "before", "bank", "all", "negative", "fewer", "word", "noname", "year", "code", "uncovered", "elsewhere")

NOTES = {  # what the reading of the paper found, by its own words
    "skipped": r"Question (\d+) was not found before this one\.",
    "nomarks": r"No marks found\.()",
    "marks": r"Several marks found: ([\d., ]+)\.(?= |$)",
    "counted": r"Counted (\d+) parts of ([\d.]+) marks each\.",
    "strange": r"The paper names outcome ([\d., ]+), which is not in the specification\.",
    "split": r"The paper names more than one outcome: ([\d., ]+)\.(?= )",
    "unread": r"Has (.+?)\. Mateen reads text only",
    "cover": r"The cover gives this question ([\d.]+) marks\.",
}
TOTAL = re.compile(r"The paper's total is ([\d.]+) marks, but its questions add up to ([\d.]+)\.")
CHOOSE = "Students may leave out some questions"

ALPHABETS = ("ABCDEFGH", "abcdefgh", "ابجدهوزح")
LETTER = re.compile(r"(?:^|(?<=\s))[(\[]?(?:([A-Ha-h])|([أابجدوزح]|هـ|ه))\s*[).\]\-](?=\s|\S{2})", re.MULTILINE)
ANSWER = re.compile(
    r"^\s*(?:(?:the\s+)?(?:model|correct|right)\s+)?(?:answer|ans|solution)(?:\s+key)?\s*[:=]\s*(.*[^\W_].*)$"
    r"|^\s*(?:ال)?(?:[إا]جاب[ةه]|جواب|حل)(?:\s+(?:الصحيح[ةه]?|النموذجي[ةه]?))?\s*[:=]\s*(.*[^\W_].*)$",
    re.IGNORECASE | re.MULTILINE,
)
TO_CHOOSE = re.compile(r"_{2,}|\.{3,}|…|/|\bor\b|(?<!\w)[أا]و(?!\w)|\b[A-D]\b\W+\b[B-E]\b", re.IGNORECASE)  # a place for the answer, or a choice of answers
JUDGED = re.compile(r"[(\[]\s*(?:true|false|صح|خط[أا]|✓|✔|✗|✘)\s*[)\]]", re.IGNORECASE)
TOLD_TO = re.compile(r"\b(?:or|write|put|mark|use|tick)\b|(?<!\w)(?:[أا]و|ضع|ضعي|[اأ]كتب|علام[ةه]|كلم[ةه])(?!\w)", re.IGNORECASE)
TASK = re.compile(
    r"\W*(?:define|explain|list|compare|write|draw|state|describe|discuss|calculate|compute|find|prove|show|give|name|convert|design|implement|trace|identify|what|why|how"
    r"|عر[ّ]?ف|[اأ]شرح|[اأ]ذكر|قارن|[اأ]كتب|[اأ]رسم|[اأ]حسب|ناقش|وضح|وضّح|[اأ]ثبت|حول|حوّل|صمم|صمّم|ما|لماذا|كيف)(?!\w)",
    re.IGNORECASE,
)
TICK = re.compile(r"[✓✔☑]|^\*(?!\*)|(?<!\*)\*$")
_NEAR = r"(?:(?!\b(?:when|if|that|whose|where|because|since)\b|إذا|اذا|عندما|التي|الذي)[^.?؟\n]){0,45}?"
NEGATIVE = re.compile(  # in capitals it stands out already
    rf"\b(?:[Ww]hich|[Ff]ollowing)\b{_NEAR}\b(not|except|incorrect|false)\b|(?:(?<!\w)[أا]ي(?!\w)|يلي|التالي[ةه]|الآتي[ةه]?){_NEAR}(?<!\w)(ليست?|لا يعد|لا تعد)(?!\w)|(?<!\w)(ما عدا|ماعدا|باستثناء)(?!\w)"
)
TWICE = re.compile(r"(?<![\w-])(the|an|of|to|in|is|are|for|on|with|and|by|في|من|على|عن|إلى|الى|هو|هي|أن|التي|الذي|مع)[ \t]+\1(?![\w-])", re.IGNORECASE)
WHO = re.compile(r"\bname\b|\bstudent\s+(?:id|no|number)\b|اسم\s+الطالب|(?<!\w)الاسم(?!\w)|الرقم\s+الجامعي", re.IGNORECASE)
KEY = re.compile(r"\banswer\s+key\b|\bmodel\s+answers?\b|\bmarking\s+(?:scheme|guide)\b|نموذج\s+(?:ال)?[إا]جاب|ال[إا]جاب(?:ة|ات)\s+النموذجية", re.IGNORECASE)
COURSE = re.compile(r"\b([A-Z]{2,5})[ \-]?(\d{3,4})\b")
SIGNS = re.compile(r"\w+|[^\w\s.,،:;؛?؟()\[\]\"'“”]")


def _bare(text: str) -> str:
    """A question without its number and its marks."""
    text = LEAD.sub("", _digits(text), count=1)
    if start := NAMED.match(text) or PLAIN.match(text):
        text = text[start.end() :]
    return MARKS.sub(" ", "\n".join(x for x in text.split("\n") if _total(x) is None))


def _said(stem: str, options: Sequence[str]) -> list[str]:
    """The words, numbers and signs that make a question what it is, whatever the order of its options."""
    return [w for t in (stem, *sorted(o.casefold() for o in options)) for w in SIGNS.findall(t.translate(DIGITS).casefold())]


def _options(text: str, listed: set[str]) -> tuple[str, list[tuple[str, str]], str]:
    """What stands before the options, the options with their letters, and a letter that was left out or used twice."""
    stem, found, odd = _lettered(text, listed)
    tasks = sum(bool(TASK.match(t)) or t.rstrip().endswith(("?", "؟")) or bool(MARKS.search(_digits(t))) for _, t in found)
    running = any(re.search(r"(?:[,،;؛]|\b(?:or|and)|\s[أا]?و)$", t) for _, t in found)  # a) and b) in the middle of a sentence
    return (text, [], "") if running or 2 * tasks >= len(found) else (stem, found, odd)


def _lettered(text: str, listed: set[str]) -> tuple[str, list[tuple[str, str]], str]:
    best: list[tuple[str, int, int, int]] = []
    chain: list[tuple[str, int, int, int]] = []
    for m in LETTER.finditer(text.replace("أ", "ا")):
        sign = (m[1] or m[2])[0]
        alphabet = next(a for a in ALPHABETS if sign in a)
        at, first = alphabet.index(sign), m.start() == 0 or text[m.start() - 1] == "\n"
        if chain and sign in next(a for a in ALPHABETS if chain[-1][0] in a) and (at == chain[-1][1] + 1 or first and at in (chain[-1][1], chain[-1][1] + 2)):
            chain.append((sign, at, m.start(), m.end()))
        elif at == 0:
            chain = [(sign, at, m.start(), m.end())]
        if len(chain) > len(best):
            best = list(chain)
    if len(best) >= 3:
        ends = [*(b[2] for b in best[1:]), len(text)]
        found = [(b[0], text[b[3] : end].strip()) for b, end in zip(best, ends, strict=True)]
        found[-1] = found[-1][0], found[-1][1].split("\n")[0]
        odd = next((_missing(b, a) for a, b in zip(best, best[1:]) if b[1] != a[1] + 1), "")
        return text[: best[0][2]], found, odd
    lines = text.split("\n")
    begin = next((n for n in range(1, len(lines)) if lines[n] in listed), len(lines))
    rest = lines[begin:]
    while rest and rest[-1] not in listed:
        rest.pop()
    if 3 <= len(rest) <= 8 and all(x in listed for x in rest):  # lettered by Word itself
        return "\n".join(lines[:begin]), list(zip("ABCDEFGH", rest, strict=False)), ""
    return text, [], ""


def _missing(now: tuple, before: tuple) -> str:
    """The letter that is missing between two, or the one that stands twice."""
    alphabet = next(a for a in ALPHABETS if before[0] in a)
    return alphabet[before[1] + 1] if now[1] > before[1] else before[0]


def _find(kind: str, *say: object, must: bool | None = None) -> dict:
    return {"kind": kind, "say": [str(x) for x in say], "must": kind in MUST if must is None else must}


def _look(p) -> frozenset:
    """How a whole line was made to stand out."""
    marks = []
    for run in (r for r in p.iter() if _name(r) == "r" and _shown_text(r)):
        props = _child(run, "rPr")
        of = {_name(e): next((v for k, v in e.attrib.items() if k.endswith("}val")), "") for e in props} if props is not None else {}
        color = of.get("color", "auto").lower()
        marks.append({k for k, on in (("highlight", of.get("highlight", "none") != "none" or "shd" in of), ("bold", "b" in of and of["b"] not in ("0", "false")),
                                      ("line", of.get("u", "none") != "none"), ("color", color not in ("auto", "000000"))) if on})  # fmt: skip
    return frozenset(set.intersection(*marks)) if marks else frozenset()


class Paper:
    """One exam as it was read, and what its own words show. What depends on the course is added later."""

    def __init__(self, path: Path, names: list[str], codes: list[str]):
        self.path, self.seen = path, stamp(path)
        doc = _open(path)
        self.questions: list[Question] = read_questions(path, names, codes, doc)
        self.guess = next(iter({q.assessment for q in self.questions if q.assessment}), "") if len({q.assessment for q in self.questions}) == 1 else ""
        self.guess = self.guess or ("" if any(q.assessment for q in self.questions) else _assessment_in(path.stem, names, file_name=True))
        blocks = list(_blocks(doc.element.body))
        listed = {_text(b).strip() for kind, b in blocks if kind == "p" and (_child(b, "pPr", "numPr") is not None or _style(b, doc).startswith("List"))} - {""}
        self.stems, self.options, self.finds = [], [], []
        self.whole: list[dict] = []
        for q in self.questions:
            stem, options, odd = _options(q.text, listed)
            self.stems.append(_bare(stem).strip())
            self.options.append(options)
            self.finds.append(self._own(q, options, odd, codes))
        self.keys = [" ".join(_said(s, [t for _, t in o])) for s, o in zip(self.stems, self.options, strict=True)]  # the same after an edit elsewhere
        self.said = [_said(s, [t for _, t in o]) for s, o in zip(self.stems, self.options, strict=True)]
        self._marked_by_look([b for kind, b in blocks if kind == "p"])
        self._between()
        self.head = "" if path.suffix.lower() in BOOKS else self._top(doc, blocks)

    def _own(self, q: Question, options: list[tuple[str, str]], odd: str, codes: list[str]) -> list[dict]:
        finds = []
        for kind, words in NOTES.items():
            if (m := re.search(words, q.note)) and (codes or kind != "strange"):
                finds.append(_find(kind, *(x for x in m.groups() if x)))
        if m := TOTAL.search(q.note):
            self.whole.append(_find("total", *m.groups()))
        if CHOOSE in q.note and not any(f["kind"] == "choose" for f in self.whole):
            self.whole.append(_find("choose"))
        given = any(not TO_CHOOSE.search(m[1] or m[2]) for m in ANSWER.finditer(q.text))
        if given or not options and any(len(JUDGED.findall(x)) == 1 and not TOLD_TO.search(x) for x in MARKS.sub(" ", _digits(q.text)).split("\n")):
            finds.append(_find("answer"))
        ticked = [letter for letter, text in options if TICK.search(text)]
        if len(ticked) == 1:
            finds.append(_find("marked", ticked[0]))
        if odd:
            finds.append(_find("letter", odd))
        seen: dict[str, str] = {}
        for letter, text in options:
            text = " ".join(text.split()).rstrip(".،,")
            words = bool(re.fullmatch(r"[^\W\d_]{3,}(?: [^\W\d_]{2,})*", text))
            same = next((k for k in seen if k == text or words and k.casefold() == text.casefold()), None)
            if same is not None and text:
                finds.append(_find("option", seen[same], letter))
                break
            seen[text] = letter
        if options:
            if any(OTHERS.search(text) for _, text in options):
                finds.append(_find("all"))
            stem = q.text[: q.text.find(options[0][1])] if options[0][1] else q.text
            if m := NEGATIVE.search(stem):
                finds.append(_find("negative", m[1] or m[2] or m[3]))
        if m := TWICE.search(q.text):
            finds.append(_find("word", " ".join(m[0].split())))
        return finds

    def _marked_by_look(self, blocks: list) -> None:
        """One option in bold or in colour, and the others not: the answer that was marked for the key."""
        looks: dict[str, frozenset] = {}
        for b in blocks:
            if text := _text(b).strip():
                looks.setdefault(text, _look(b))
        for q, options, finds in zip(self.questions, self.options, self.finds, strict=True):
            if any(f["kind"] == "marked" for f in finds):
                continue
            lines = [next((x for x in q.text.split("\n") if text and x.strip().endswith(text)), None) for _, text in options]
            if not lines or None in lines or len(set(lines)) != len(lines):
                continue
            shown = [looks.get(x.strip(), frozenset()) for x in lines]
            for mark in ("highlight", "color", "bold", "line"):
                if sum(mark in s for s in shown) == 1:
                    finds.append(_find("marked", options[next(n for n, s in enumerate(shown) if mark in s)][0]))
                    break

    def _between(self) -> None:
        last: tuple[str, int, str] | None = None
        used: set[str] = set()
        sizes = [len(o) for o in self.options if o]
        usual, often = Counter(sizes).most_common(1)[0] if sizes else (0, 0)
        for n, q in enumerate(self.questions):
            m = re.fullmatch(r"Q(\d+)([^\W\d_]?)", q.label)
            if m:
                if not last or q.assessment != last[0] or int(m[1]) == 1 and last[1] > 1:
                    used = set()  # a new part of the paper
                if q.label in used:
                    self.finds[n].append(_find("number", q.label))
                used.add(q.label)
                last = q.assessment, int(m[1]), m[2]
            if self.options[n] and len(self.options[n]) < usual and often >= 2:
                self.finds[n].append(_find("fewer", len(self.options[n]), usual))
            for k in range(n):
                if self._parts(k, n):
                    continue
                if kind := alike(self.said[k], self.said[n]):
                    self.finds[n].append(_find(kind, self.questions[k].label))
                    break

    def _parts(self, a: int, b: int) -> bool:
        one, two = (re.fullmatch(r"(Q\d+)[^\W\d_]", self.questions[n].label) for n in (a, b))
        return bool(one and two and one[1] == two[1])

    def _top(self, doc, blocks: list) -> str:
        """All that stands above the first question, and in the header and footer of the page."""
        first = self.questions[0].text.split("\n")[0].strip()
        above = []
        for kind, b in blocks:
            text = _text(b) if kind == "p" else "\n".join(" ".join(r) for r in _rows(b))
            if first and first in text:
                break
            above.append(text)
        else:
            return ""  # the first question was not found again, so nothing is said of what is above it
        for section in doc.sections:
            for part in (section.header, section.first_page_header, section.footer):
                above += [_text(p) for p in part._element.iter() if _name(p) == "p"]
        return "\n".join(above) or " "


def alike(a: list[str], b: list[str]) -> str:
    """Whether two questions are the same, or nearly. Other numbers or signs make another question."""
    if len(a) < 4 or len(b) < 4:
        return ""
    if a == b:
        return "same"
    if min(len(a), len(b)) < 8 or [w for w in a if not w[0].isalpha()] != [w for w in b if not w[0].isalpha()]:
        return ""
    negatives = {"not", "except", "ليس", "ليست", "عدا", "غير", "لا"}
    return "close" if negatives & set(a) == negatives & set(b) and SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.9 else ""


class OwnExam:
    """The exam under the eye of the instructor. course is what the open course file says, or None."""

    def __init__(self, engine: str, bank):
        self.engine, self.bank = engine, bank
        self.progress: list[int] | None = None
        self.trouble = ""
        self._stopped = False
        self._local: LocalModel | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._empty()

    def _empty(self) -> None:
        self.paper: Paper | None = None
        self.path: Path | None = None
        self.why, self._for = "", ""
        self._read_as: tuple | None = None  # the file and the course as they were at the last reading
        self._earlier: list[tuple[str, Paper]] = []
        self._unread: list[str] = []
        self._chosen: dict[str, str] = {}  # outcomes by the words of the question: they outlive an edit of the file
        self._proposed: dict[str, tuple[str, str]] = {}

    # --- Files

    def take(self, path: Path, course: dict | None) -> None:
        with self._lock:
            if self.progress:
                return
            if self.path != Path(path):
                earlier, unread = self._earlier, self._unread
                self._empty()
                self._earlier, self._unread = earlier, unread
            self.path, self.trouble = Path(path), ""
            self._read(course)

    def _read(self, course: dict | None) -> bool:
        names, codes = ([a["name"] for a in course["assessments"]], [o["code"] for o in course["outcomes"]]) if course else ([], [])
        self._read_as = self._now(course)
        try:
            self.paper, self.why = Paper(self.path, names, codes), ""
        except InputError as e:
            self.paper, self.why = None, " ".join(e.problems)
            return False
        except OSError:
            self.paper, self.why = None, f"{self.path.name}: the file cannot be opened."
            return False
        if not self._for or self._for not in names:
            self._for = self.paper.guess if self.paper.guess in names else ""
        return True

    def _now(self, course: dict | None) -> tuple:
        try:
            file = stamp(self.path)
        except OSError:
            file = None
        return file, *(tuple(x[k] for x in course[part]) if course else () for part, k in (("assessments", "name"), ("outcomes", "code")))

    def again(self, course: dict | None) -> bool:
        """Read it once more when it was edited, or another course is open. What was read stays while the file is away or half saved."""
        with self._lock:
            now = self._now(course) if self.path and not self.progress else None
            if not now or not now[0] or now == self._read_as:
                return False
            before = self.paper
            if self._read(course):
                return True
            if before:
                self.paper, self.why = before, ""
            return False

    def forget(self) -> None:
        """Another course: the outcomes of the last one mean nothing in it."""
        self.stop()
        self._chosen, self._proposed, self._for = {}, {}, ""

    def earlier_clear(self) -> None:
        self._earlier, self._unread = [], []

    def earlier(self, paths: Sequence[Path]) -> None:
        with self._lock:
            self._unread = []
            for path in map(Path, paths):
                if path == self.path or len(self._earlier) >= MOST_EARLIER:
                    continue
                try:
                    read = Paper(path, [], [])
                except (InputError, OSError):
                    self._unread.append(path.name)
                    continue
                self._earlier = [*(e for e in self._earlier if e[1].path != path), (path.name, read)]

    def clear(self) -> None:
        with self._lock:
            if not self.progress:
                self._empty()
                self.trouble = ""

    # --- What the instructor says

    def assess(self, name: str, course: dict | None) -> str:
        if name and (not course or name not in [a["name"] for a in course["assessments"]]):
            return "value"
        self._for = name
        return ""

    def outcome(self, n: int, code: str, course: dict | None) -> str:
        if not self.paper or type(n) is not int or not 0 <= n < len(self.paper.questions) or not course or code not in ["", *(o["code"] for o in course["outcomes"])]:
            return "value"
        self._chosen[self.paper.keys[n]] = code
        return ""

    # --- The model

    def link(self, model: Path, course: dict | None) -> None:
        with self._lock:
            if self.progress or not self.paper or not course:
                return
            codes = [o["code"] for o in course["outcomes"]]
            open_ones = [(k, q) for q, k in zip(self.paper.questions, self.paper.keys, strict=True) if not self._of(q, k, codes)[1] and not q.codes]
            clos = [SimpleNamespace(code=o["code"], text=o["text"]) for o in course["outcomes"] if o["text"]]
            if not open_ones or not clos:
                return
            self.progress, self.trouble, self._stopped = [0, len(open_ones)], "", False
            self._thread = threading.Thread(target=self._run, args=(model, open_ones, clos))
            self._thread.start()

    def _run(self, model: Path, mine: list[tuple[str, Question]], clos: list) -> None:
        asked = [q for _, q in mine]

        def done(n: int) -> None:
            self.progress = [n, len(asked)]

        try:
            self._local = local = LocalModel(model, self.engine)
            if self._stopped:
                return
            with local:
                try:
                    answers = propose(asked, clos, local.link, done)
                except Interrupted as e:  # what was finished is still useful
                    answers = e.questions
                    self.trouble = "" if self._stopped else str(e)
            for (key, q), a in zip(mine, answers, strict=True):
                self._proposed[key] = a.outcome, a.note.removesuffix(q.note).strip()
        except EngineError as e:
            self.trouble = "" if self._stopped else str(e)
        except Exception as e:  # there is no console to show it
            self.trouble = f"{type(e).__name__}: {e}"
        finally:
            self._local = self.progress = None

    def stop(self) -> None:
        self._stopped = True
        if local := self._local:
            local.stop()

    def close(self) -> None:
        if self._thread:
            self._thread.join()

    # --- What the page shows

    def _of(self, q: Question, key: str, codes: list[str]) -> tuple[str, bool, str]:
        """The outcome of a question, whether a person said so, and what the model said beside it."""
        if key in self._chosen and self._chosen[key] in ["", *codes]:
            return self._chosen[key], bool(self._chosen[key]), ""
        if q.outcome in codes:
            return q.outcome, True, ""
        code, note = self._proposed.get(key, ("", ""))
        return (code, False, note) if code in codes else ("", False, note)

    def status(self, course: dict | None) -> dict:
        with self._lock:
            out = {"file": self.path.name if self.path else "", "why": self.why, "for": self._for, "earlier": [n for n, _ in self._earlier], "unread": self._unread,
                   "progress": self.progress, "trouble": self.trouble, "questions": [], "paper": [], "total": "", "cover": {}, "open": 0}  # fmt: skip
            if not self.paper:
                return out
            return out | self._told(self.paper, course)

    def _told(self, paper: Paper, course: dict | None) -> dict:
        codes, by = ([o["code"] for o in course["outcomes"]], {o["code"]: o["by"] for o in course["outcomes"]}) if course else ([], {})
        mine = [n for n, q in enumerate(paper.questions) if not self._for or q.assessment in ("", self._for)] or list(range(len(paper.questions)))
        bank = [(_said(e["question"], e["options"]), max(e["used"], default="")) for e in self.bank.entries()]
        shown, cover, waiting = [], {}, 0
        for n in mine:
            q, finds = paper.questions[n], list(paper.finds[n])
            if found := next(((name, old.questions[k].label) for name, old in self._earlier for k, said in enumerate(old.said) if alike(said, paper.said[n])), None):
                finds.append(_find("before", *found))
            elif (day := next((day for said, day in bank if alike(said, paper.said[n]) == "same"), None)) is not None:
                finds.append(_find("bank", *([day] if day else [])))
            code, sure, note = self._of(q, paper.keys[n], codes)
            waiting += not sure
            if code:
                count, marks = cover.get(code, (0, Fraction(0)))
                cover[code] = count + 1, marks + Fraction(str(q.marks or 0))
                if sure and self._for and by[code] and self._for not in by[code]:
                    finds.append(_find("elsewhere", code, "، ".join(by[code])))
            shown.append({"id": n, "label": q.label, "text": q.text, "marks": "" if q.marks is None else told(Fraction(str(q.marks))), "outcome": code, "sure": sure,
                          "note": note, "finds": sorted(finds, key=lambda f: not f["must"])})  # fmt: skip
        total = sum((Fraction(str(paper.questions[n].marks or 0)) for n in mine), Fraction(0))
        whole = [*paper.whole, *self._head(paper.head, course)]
        if course and self._for and not waiting:
            left = [c for c in codes if self._for in by[c] and c not in cover]
            whole += [_find("uncovered", "، ".join(left))] if left else []
        shares = {c: [n, told(m), round(100 * m / total) if total else 0] for c, (n, m) in sorted(cover.items())}
        return {"questions": shown, "paper": sorted(whole, key=lambda f: not f["must"]), "total": told(total), "cover": shares, "open": waiting if course else 0}

    def _head(self, head: str, course: dict | None) -> list[dict]:
        if not head:
            return []
        finds, latin = [], head.translate(DIGITS)
        if KEY.search(head):
            finds.append(_find("key"))
        if not WHO.search(head):
            finds.append(_find("noname"))
        if course:
            years, now = sorted(set(re.findall(r"(?<!\d)20\d\d(?!\d)", latin))), re.findall(r"20\d\d", course["year"].translate(DIGITS))
            if years and now and not set(years) & set(now):
                finds.append(_find("year", ", ".join(years), course["year"]))
            codes = ["".join(m) for m in COURSE.findall(latin)]
            own = COURSE.search(course["code"].translate(DIGITS))
            if own and codes and "".join(own.groups()) not in codes:
                finds.append(_find("code", codes[0], course["code"]))
        return finds
