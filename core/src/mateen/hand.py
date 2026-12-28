"""Read handwritten answers from pictures with two models on this computer. A reading is a draft: only the instructor's text is kept.

The model made for Arabic leads on Arabic, Mateen's own on English and code. Where the two differ, the word is marked.
Measured in docs/superpowers/specs/2026-12-25-exams-design.md.
"""

import re
import subprocess
import sys
import tempfile
import threading
from base64 import b64encode
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment
from PIL import Image, ImageOps

from .engine import AT_ONCE, EngineError, LocalModel
from .fetch import Bundle, FetchError, readers
from .files import keep
from .matrix import fit_page, put
from .sheet import rows, sheet

WIDTH = 1400  # the readers were measured with pictures of this width
WIDE = 1800  # Arabic is read once more at this one
MOST_ROWS = 40  # of writing on one page, for the reading row by row
WEAK = 0.75  # with more of its words in doubt than this, a reading saves the instructor little work
AREA = WIDTH * 2000  # a whole page: more would not fit in what the model reads at once
MARGIN = 20
IPHONE = {".heic", ".heif"}  # read by macOS itself: the free readers are under the GPL, or have a known hole
KINDS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"} | (IPHONE if sys.platform == "darwin" else set())
MOST_TEXT = 32_000  # what one Excel cell holds
# One for all languages: what is on the page is not known before it is read.
MATEEN = "Copy the student's handwritten answer (text or program code) exactly as it is written. Keep every mistake: do not correct, complete or add anything. Where a word is unclear write [?]. Write the text only."
NUQTA = "Transcribe the Arabic text in this image exactly as written. Include only the diacritics (tashkeel) that are visible in the image."

Reading = tuple[str, bool]  # the text, and whether the model came to its end
Pieces = list[tuple[str, bool]]  # the text in order, and whether each piece is in doubt


class TooLong(Exception):
    """Neither model came to the end of the page."""


def upright(path: Path) -> Image.Image:
    """Upright and grey."""
    if path.suffix.lower() in IPHONE:
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "photo.jpg"
            command = ["/usr/bin/sips", "-s", "format", "jpeg", "-Z", str(WIDTH * 2), str(path.absolute()), "--out", str(copy)]
            try:
                subprocess.run(command, capture_output=True, timeout=60, check=True)
            except subprocess.SubprocessError as e:
                raise OSError(str(e)) from None
            return upright(copy)
    try:
        with Image.open(path) as photo:
            photo.draft("L", (WIDTH * 2, WIDTH * 2))  # a large photo is read small at once
            return ImageOps.exif_transpose(photo).convert("L")
    except (Image.DecompressionBombError, ValueError, SyntaxError, EOFError) as e:
        raise OSError(str(e)) from None


def _png(grey: Image.Image, width: int = WIDTH, larger: bool = False) -> bytes:
    page = Image.new("L", (grey.width + 2 * MARGIN, grey.height + 2 * MARGIN), 255)
    page.paste(grey, (MARGIN, MARGIN))
    scale = min(width / page.width, (width * 2000 / (page.width * page.height)) ** 0.5)
    if scale < 1 or larger:
        page = page.resize((max(1, int(page.width * scale)), max(1, int(page.height * scale))), Image.LANCZOS)
    out = BytesIO()
    page.save(out, "PNG")
    return out.getvalue()


def prepare(path: Path) -> bytes:
    """The picture as Mateen's model gets it and as the page shows it: upright, grey, small, and without where it was taken."""
    return _png(upright(path))


def clean(text: str) -> str:
    """Without the fence that models put around code."""
    fence = re.fullmatch(r"\s*```[\w+-]*\n(.*?)\n?```\s*", text, re.DOTALL)
    return fence[1] if fence else text


def _plain(word: str) -> str:
    """Letter forms that people write differently are not a difference in reading."""
    word = re.sub("[\u064b-\u0652\u0640]", "", word.lower())
    return re.sub("[أإآٱ]", "ا", word).replace("ى", "ي").replace("ة", "ه").replace("’", "'").replace("“", '"').replace("”", '"')


_WORD = r"[\w\u064b-\u0652\u0640]+"


def _tokens(text: str, signs: bool) -> tuple[list[re.Match], list[str]]:
    found = list(re.finditer(_WORD + r"|[<>=!&|]+|[^\w\s]" if signs else _WORD, text))
    return found, [_plain(t[0]) for t in found]


def _differ(mine: list[str], theirs: list[str]) -> set[int]:
    """The places in mine that theirs does not confirm."""
    doubt = set()
    for kind, a, b, _, _ in SequenceMatcher(None, mine, theirs, False).get_opcodes():
        if kind == "insert" and mine:  # something here that mine does not have
            doubt.add(min(a, len(mine) - 1))
        elif kind != "equal":
            doubt.update(range(a, b))
    return doubt


def compare(main: str, *others: str, signs: bool = False) -> Pieces:
    """main cut into pieces, with the words that some other reading does not confirm. signs: commas and brackets count too."""
    found, mine = _tokens(main, signs)
    doubt = set().union(*(_differ(mine, _tokens(other, signs)[1]) for other in others))
    pieces: Pieces = []
    at = 0
    for n in sorted(doubt):
        start, end = found[n].span()
        if start > at:
            pieces.append((main[at:start], False))
        pieces.append((main[start:end], True))
        at = end
    if main[at:]:
        pieces.append((main[at:], False))
    return pieces


def choices(pieces: Pieces, readings: list[str], signs: bool = False) -> list[list[str]]:
    """For each doubtful piece, the other words that the readings have in its place."""
    main, at, places = "".join(text for text, _ in pieces), 0, {}
    for text, doubt in pieces:
        if doubt:
            places[at] = []
        at += len(text)
    found, mine = _tokens(main, signs)
    for other in readings:
        tokens, theirs = _tokens(other, signs)
        for kind, a, b, c, d in SequenceMatcher(None, mine, theirs, False).get_opcodes():
            if kind != "replace" or b - a != d - c:
                continue
            for n in range(b - a):
                offered, word = places.get(found[a + n].start()), tokens[c + n][0]
                if offered is not None and word not in offered and theirs[c + n] != mine[a + n]:
                    offered.append(word)
    return list(places.values())


def vote(readings: list[str]) -> str:
    """The first reading, with a word changed where more than half of all the readings agree on another, or on none."""
    found, mine = _tokens(readings[0], False)
    said: list[list[tuple[str, str]]] = [[(word, token[0])] for word, token in zip(mine, found, strict=True)]
    for other in readings[1:]:
        tokens, theirs = _tokens(other, False)
        for kind, a, b, c, d in SequenceMatcher(None, mine, theirs, False).get_opcodes():
            for n in range(a, b):
                if kind == "delete":
                    said[n].append(("", ""))
                elif b - a == d - c:  # word for word
                    said[n].append((theirs[c + n - a], tokens[c + n - a][0]))
    text, at = "", 0
    for token, words in zip(found, said, strict=True):
        text += readings[0][at : token.start()]
        count = [sum(word == w for w, _ in words) for word, _ in words]
        best = max(range(len(words)), key=count.__getitem__)
        text += words[best][1] if 2 * count[best] > len(readings) else token[0]
        at = token.end()
    return text + readings[0][at:]


def _arabic(text: str) -> bool:
    return len(re.findall(r"[\u0621-\u064a]", text)) >= max(1, len(re.findall(r"[a-zA-Z]", text)))


def join(mateen: Reading, *nuqta: Reading) -> tuple[str, Pieces]:
    """Which reader leads, and its text. Nothing: there is no writing on the page. nuqta: its readings, the best first."""
    # A reading that was cut confirms nothing: it often repeats one line without end.
    whole = [clean(text) for text, ended in nuqta if ended]
    seen = [text for text in whole if re.search(r"\w", text)]
    ours = clean(mateen[0])
    if not re.search(r"\w", ours + "".join(text for text, _ in nuqta)):
        return "", []
    arabic = _arabic(" ".join([ours, *(text for text, _ in nuqta[:1])]))
    said = {"mateen": ours if mateen[1] and re.search(r"\w", ours) else "", "nuqta": vote(seen) if seen else ""}
    order = ("nuqta", "mateen") if arabic else ("mateen", "nuqta")
    lead = next((name for name in order if said[name]), None)
    if lead is None:
        raise TooLong
    against = [said["mateen"], *whole] if lead == "nuqta" else [said["nuqta"]]
    return lead, compare(said[lead], *against, signs=not arabic)


def weak(pieces: Pieces) -> bool:
    """So much is in doubt that a better photo may help more than correcting."""
    words = [doubt for text, doubt in pieces for _ in re.findall(_WORD, text)]
    return len(words) >= 8 and sum(words) > WEAK * len(words)


@dataclass
class Paper:
    id: int
    path: Path
    state: str = "new"  # new, read, blank, long, broken, kind (a file type that is not read), approved
    mateen: Reading | None = None
    pieces: Pieces | None = None
    text: str | None = None  # the instructor's
    choices: list[list[str]] | None = None  # for each doubtful piece, what other readings say


class Desk:
    """The pictures of one sitting. The page is given names and ids, never places."""

    def __init__(self, engine: str, folder: Path):
        self.engine, self.folder = engine, folder
        self.papers: list[Paper] = []
        self.progress: list[int] | None = None  # while the models read
        self.trouble = ""
        self._next = 1
        self._local: LocalModel | None = None
        self._stopped = False
        self._thread: threading.Thread | None = None
        self._saved: tuple[Path, tuple[int, int]] | None = None
        self.fetch: Bundle = readers(folder)
        self.getting, self.get_trouble = False, ""
        self._lock = threading.Lock()

    def status(self) -> dict:
        return {
            "papers": [{"id": p.id, "name": p.path.name, "state": p.state, "weak": weak(p.pieces or [])} for p in self.papers],
            "reading": self.progress,
            "ready": self.fetch.ready(),
            "trouble": self.trouble,
            "saved": self._saved[0].name if self._saved else "",
            "getting": {
                "state": "" if not self.getting else "checking" if self.fetch.checking else "getting",
                "done": self.fetch.done,
                "all": self.fetch.size,
                "trouble": self.get_trouble,
            },
        }

    # --- The pictures

    def take(self, paths: list[Path]) -> None:
        with self._lock:
            if self.progress:
                return
            here = {p.path for p in self.papers}
            for path in dict.fromkeys(paths):
                if path not in here:
                    self.papers.append(Paper(self._next, path, "new" if path.suffix.lower() in KINDS else "kind"))
                    self._next += 1

    def clear(self) -> None:
        """The file of approved answers stays where it is."""
        with self._lock:
            if not self.progress:
                self.papers, self._saved, self.trouble = [], None, ""

    def paper(self, n: int) -> dict | None:
        found = next((p for p in self.papers if p.id == n), None)
        if found is None:
            return None
        try:
            picture = "data:image/png;base64," + b64encode(prepare(found.path)).decode() if found.state != "kind" else ""
        except OSError:
            picture = ""
        return {"id": n, "name": found.path.name, "state": found.state, "picture": picture, "pieces": found.pieces or [], "choices": found.choices or [], "text": found.text}

    # --- Reading: one model after the other, because both together would need 5 GB of memory

    def read(self, model: Path) -> None:
        with self._lock:
            waiting = [p for p in self.papers if p.state == "new"]
            if self.progress or not waiting or not self.fetch.ready():
                return
            self.progress, self.trouble, self._stopped = [0, 2 * len(waiting)], "", False
            self._thread = threading.Thread(target=self._read, args=(model, waiting))
            self._thread.start()

    def _read(self, model: Path, papers: list[Paper]) -> None:
        try:
            eyes, nuqta, nuqta_eyes = (part.path for part in self.fetch.parts)
            self._with(model, eyes, [p for p in papers if not p.mateen], self._first)
            self.progress = [len(papers), 2 * len(papers)]
            self._with(nuqta, nuqta_eyes, [p for p in papers if p.state == "new"], self._second)
        except EngineError as e:
            if not self._stopped:
                self.trouble = str(e)
        except Exception as e:  # there is no console to show it
            self.trouble = f"{type(e).__name__}: {e}"
        finally:
            self.progress = None

    def _with(self, model: Path, eyes: Path, papers: list[Paper], work: Callable[[LocalModel, Paper], None]) -> None:
        if not papers or self._stopped:
            return
        self._local = local = LocalModel(model, self.engine, eyes)
        if self._stopped:  # asked to stop just before the model existed
            return
        try:
            with local, ThreadPoolExecutor(AT_ONCE) as pool:
                tasks = [pool.submit(work, local, p) for p in papers]
                try:
                    for task in tasks:
                        task.result()
                        self.progress = [self.progress[0] + 1, self.progress[1]]
                except BaseException:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise
        finally:
            self._local = None

    def _first(self, local: LocalModel, paper: Paper) -> None:
        try:
            paper.mateen = local.read(prepare(paper.path), MATEEN)
        except OSError:
            paper.state = "broken"

    def _second(self, local: LocalModel, paper: Paper) -> None:
        try:
            photo = upright(paper.path)
            alone = sheet(photo)
            nuqta = self._nuqta(local, alone or photo, paper.mateen)
            # A shadow can look like the edge of the sheet. Then part of the writing is gone: read the whole photo.
            if alone and paper.mateen[1] and len(nuqta[0][0].split()) < 0.8 * len(paper.mateen[0].split()):
                nuqta = self._nuqta(local, photo, paper.mateen)
            lead, paper.pieces = join(paper.mateen, *nuqta)
            paper.choices = choices(paper.pieces, [clean(text) for text, _ in (paper.mateen, *nuqta)], signs=lead == "mateen")
            paper.state = "read" if lead else "blank"
        except TooLong:
            paper.state = "long"
        except OSError:
            paper.state = "broken"

    def _nuqta(self, local: LocalModel, page: Image.Image, mateen: Reading) -> list[Reading]:
        """Arabic is read three times: the readings correct one another, and what they differ on is marked."""
        first = local.read(_png(page), NUQTA)
        if not _arabic(f"{mateen[0]} {first[0]}"):
            return [first]
        found = [local.read(_png(page, WIDE, larger=True), NUQTA), first]
        if 0 < len(parts := rows(page)) <= MOST_ROWS:
            each = [local.read(_png(part), NUQTA) for part in parts]
            found.append(("\n".join(text for text, _ in each), all(ended for _, ended in each)))
        return found

    def stop(self) -> None:
        self._stopped = True
        if local := self._local:
            local.stop()

    def close(self) -> None:
        self.stop()
        self.stop_getting()
        if self._thread:
            self._thread.join()

    # --- The instructor's yes

    def approve(self, n: int, text: str) -> str:
        """Saved at once. Returns why it was not, as in a review."""
        text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(text).replace("\r\n", "\n")).strip()
        with self._lock:
            paper = next((p for p in self.papers if p.id == n), None)
            if paper is None or paper.state not in ("read", "approved", "blank", "long") or not text or len(text) > MOST_TEXT:
                return "value"
            before = paper.text, paper.state
            paper.text, paper.state = text, "approved"
            try:
                self._save()
            except OSError:
                paper.text, paper.state = before
                return "locked"
        return ""

    def _save(self) -> None:
        kept = [p for p in self.papers if p.state == "approved"]
        book = Workbook()
        sheet = book.active
        sheet.title = "Answers"
        for col, title in enumerate(("Picture", "Text approved by the instructor"), 1):
            put(sheet, 1, col, title, head=True)
        for row, paper in enumerate(kept, 2):
            put(sheet, row, 1, paper.path.name)
            put(sheet, row, 2, paper.text)
            for col in (1, 2):
                sheet.cell(row, col).alignment = Alignment(wrap_text=True, vertical="top")
        sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 28, 100
        sheet.freeze_panes = "A2"
        fit_page(sheet)
        self._saved = keep(self._saved, kept[0].path.parent, "answers", book.save)

    @property
    def saved(self) -> Path | None:
        return self._saved[0] if self._saved else None

    # --- The files of the readers, from the internet, when the instructor asks for them

    def get(self) -> None:
        with self._lock:
            if not self.getting and not self.fetch.ready():
                self.fetch, self.get_trouble, self.getting = readers(self.folder), "", True
                threading.Thread(target=self._get, args=(self.fetch,), daemon=True).start()

    def _get(self, fetch: Bundle) -> None:
        trouble = ""
        try:
            fetch.run()
        except FetchError as e:
            trouble = str(e)
        except Exception as e:
            trouble = f"{type(e).__name__}: {e}"
        with self._lock:
            if self.fetch is fetch and not fetch.stopped:
                self.getting, self.get_trouble = False, trouble

    def stop_getting(self) -> None:
        """What came is kept, for the next time."""
        with self._lock:
            if self.getting:
                self.fetch.stop()
                self.getting = False
