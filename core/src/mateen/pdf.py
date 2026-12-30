"""Turn a PDF into the same paragraphs and tables that a Word file gives, so that one reader serves both.

A PDF holds letters at places on a page, not words in an order. Lines, paragraphs, the order of Arabic and the cells of
tables are put together again here. What the reader of the page cannot see is kept apart as hidden text.
"""

import logging
import re
import unicodedata
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pdfminer.pdftypes
import pdfplumber
import pdfplumber.page
from docx import Document
from docx.oxml import OxmlElement
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfinterp import PDFPageInterpreter

from .intake import CODE, DIGITS, LABELS, NAMED

LABEL_CELL = re.compile(rf"(?:{'|'.join(map(re.escape, LABELS))})\s*:?")
MOST_PAGES = 200
MOST_BYTES = 60_000_000
UNSEEN = (2.0, 2.0, 2.0)  # no real colour: text that the file itself says not to draw
OPEN, CLOSE = "([{«<", ")]}»>"
FLIP = str.maketrans(OPEN + CLOSE, CLOSE + OPEN)
LOOKS = str.maketrans("یکھہە", "يكههه")  # some fonts name these letters after the Persian ones that look the same
WRONG_LETTER = re.compile("[\u0621-\u064a][0-9A-Za-z#$&+<>=^_~|@]+[\u0621-\u064a]|(?<![A-Z])[Þß](?=[a-z])")  # "ا8ول" for "الأول", "Þnd" for "find"
PAGE_NUMBER = re.compile(r"\W*(?:page|صفحة)?\W*\d{1,3}(?:\s*(?:of|/|من)\s*\d{1,3})?\W*", re.IGNORECASE)
STARTS = re.compile(r"\s*(?:Q(?:uestion)?\s*(?:No)?\W{0,2}\d|السؤال|س\s*\d|[(\[]?(?:\d{1,2}|[٠-٩]{1,2}|[a-zA-Z]|[أابجدهو]|[ivx]{1,4})\s*[.):\-]\s*\D|[•▪◦●○■□➢✓]|[\-–](?:\s|[^\W\d_]{3}))", re.IGNORECASE)

logging.getLogger("pdfminer").setLevel(logging.ERROR)  # it warns about small faults of a file and may quote it


class Unreadable(Exception):
    """Why a PDF gives no text, for the instructor."""


class _Interpreter(PDFPageInterpreter):
    """The library forgets that text is drawn with nothing (modes 3 and 7). A colour that does not exist remembers it."""

    def do_TJ(self, seq) -> None:
        kept = self.graphicstate.ncolor
        if self.textstate.render in (3, 7):
            self.graphicstate.ncolor = UNSEEN
        try:
            super().do_TJ(seq)
        finally:
            self.graphicstate.ncolor = kept


pdfplumber.page.PDFPageInterpreter = _Interpreter


class _Zlib:
    """The library opens a packed part of a file whole, however large it becomes."""

    error, decompressobj = zlib.error, staticmethod(zlib.decompressobj)

    @staticmethod
    def decompress(data: bytes) -> bytes:
        unpacker = zlib.decompressobj()
        out = unpacker.decompress(data, MOST_BYTES * 2)
        if unpacker.unconsumed_tail:
            raise Unreadable("the file is too large")
        if not unpacker.eof:
            raise zlib.error("incomplete")  # as zlib.decompress does: the library then saves what it can
        return out


pdfminer.pdftypes.zlib = _Zlib


@dataclass
class Line:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float
    first: float  # width of its first word
    rtl: bool
    page: int
    kinds: set[str] = field(default_factory=set)  # "equation"


@dataclass
class Table:
    rows: list[list[str]]
    edges: list[float]
    top: float
    bottom: float
    page: int
    pages: list[int]  # of each row
    kinds: list[set[str]]  # of each row
    turned: bool = False  # its columns are read from the right


@dataclass
class Mark:
    """A picture, or text that is not seen, at its place among the lines."""

    kind: str
    top: float
    page: int
    text: str = ""


# --- Letters to lines


def _kind(text: str) -> str:
    """R for Arabic, L for Latin, D for a digit, N for the rest."""
    for c in text:
        way = unicodedata.bidirectional(c)
        if way in ("R", "AL"):
            return "R"
        if way == "L":
            return "L"
        if way in ("EN", "AN"):
            return "D"
    return "N"


def _tidy(text: str) -> str:
    text = "".join(unicodedata.normalize("NFKC", c) if "\ufb00" <= c <= "\ufdff" or "\ufe70" <= c <= "\ufefc" else c for c in text)
    text = re.sub(r"[\u0640\u00ad\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\x00-\x08\x0b-\x1f]", "", text)
    text = re.sub("[\uf000-\uf8ff]", "•", text).translate(LOOKS)
    # Some programs store the dots of a letter as a tanwin: it stands only at the end of a word.
    return re.sub(r"\u064b(?=[^\W\d_]*[^\W\d_ا])|(?<=[^اةىء\u0651])\u064b(?!ا)|\u064b(?=ا[^\W\d_])", "", text)


NUMBER = re.compile(r"[%٪]?\d+(?:[.,:/٫٬\-]\d+)*[%٪]?")


def _right_to_left(cells: list[str]) -> list[tuple[str, bool]]:
    """Cells as they stand from left to right on the page, in reading order. True: a sign that the page mirrors."""
    out: list[tuple[str, bool]] = []
    kinds = [_kind(c) for c in cells]
    end = len(cells)
    while end:
        if kinds[end - 1] == "R":
            out.append((cells[end - 1], False))
            end -= 1
            continue
        start = end
        while start and kinds[start - 1] != "R":
            start -= 1
        run, own = cells[start:end], kinds[start:end]
        strong = [n for n, k in enumerate(own) if k in "LD"]
        end = start
        if not strong:
            out += [(c, True) for c in reversed(run)]
            continue
        a, b = strong[0], strong[-1] + 1
        while a and run[a - 1] in "%٪":
            a -= 1
        while b < len(run) and run[b] in "%٪":
            b += 1
        middle = "".join(run[a:b])
        out += [(c, True) for c in reversed(run[b:])]
        if "L" in own:
            number = re.search(r"\s([.):\-]+)(\d{1,2})$", middle)  # "1. CPU" stands as "CPU .1"
            if number:
                out += [(f"{number[2]}{number[1].translate(FLIP) if number[1] in OPEN + CLOSE else number[1]} ", False)]
                middle = middle[: number.start()]
            # In "#1 (3 marks / 3 درجات)" the numbers before the Latin words stand on their right, one after another.
            while number := re.search(r"(?<=[\d(\[)\]])(\s*)([(\[)\]]?)(\s*)(\d+(?:\.\d+)?)$", middle):
                if not number[2] and not number[1] or number[2] and middle.count(number[2]) == middle.count(number[2].translate(FLIP)):
                    break
                out += [(c, True) for c in (number[4], number[3], number[2], number[1]) if c]
                middle = middle[: number.start()]
            out.append((middle, False))
        else:
            at, parts = 0, []
            for m in NUMBER.finditer(middle):
                number = m[0][1:] + m[0][0] if m[0][0] in "%٪" and m[0][-1] not in "%٪" else m[0]
                parts += [(c, True) for c in middle[at : m.start()]] + [(number, False)]
                at = m.end()
            out += reversed(parts + [(c, True) for c in middle[at:]])
        out += [(c, True) for c in reversed(run[:a])]
    return out


def _in_order(cells: list[str], from_right: bool, mirrored: bool) -> str:
    """The text of one line in reading order. from_right: the paragraph begins on the right side."""
    kinds = [_kind(c) for c in cells]
    if "R" not in kinds and ("L" in kinds or not from_right):
        return "".join(cells)

    def turn(part: list[str]) -> str:
        return "".join(c.translate(FLIP) if sign and mirrored else c for c, sign in _right_to_left(part))

    if from_right:
        return turn(cells)
    # Arabic in a line that begins on the left: each stretch of it is turned, with the numbers and brackets on its left.
    head = re.match(r"\s*(?:[0-9]{1,2}\s*[.)\-]|[•▪●○■\-–]|[(\[]?(?:[a-zA-Z]|[ivx]{1,4})[.)\]])\s*(?=[^\da-zA-Z]|\d+\s*[:/])", "".join(cells))
    at = 0
    while head and at < len(cells) and len("".join(cells[:at])) < head.end():
        at += 1
    out = cells[:at]
    while at < len(cells):
        if not mirrored and (own := re.match(r"\s*[(\[]\s*\d+(?:\.\d+)?\s+(?=[\u0621-\u064a])", "".join(cells[at:]))):
            upto = at  # "1- (3 درجات)": what opens a bracket on the left was written before the Arabic
            while len("".join(cells[at:upto])) < own.end():
                upto += 1
            out += cells[at:upto]
            at = upto
        latin = next((n for n in range(at, len(cells)) if kinds[n] == "L"), len(cells))
        arabic = [n for n in range(at, latin) if kinds[n] == "R"]
        while arabic and re.search("[٠-٩]", "".join(cells[arabic[-1] + 1 : latin])):  # these numerals go with the Arabic
            arabic.append(next(n for n in range(arabic[-1] + 1, latin) if re.search("[٠-٩]", cells[n])))
        if not arabic:
            stop = next((n for n in range(latin, len(cells)) if kinds[n] == "R"), len(cells))
            while stop < len(cells) and (kinds[stop - 1] == "D" or cells[stop - 1] in (OPEN if mirrored else CLOSE) and cells[stop - 2] in " \t"):
                stop -= 1
            out += cells[at:stop] if stop > at else cells[at : stop + 1]
            at = max(stop, at + 1)
            continue
        out.append(turn(cells[at : arabic[-1] + 1]))
        at = arabic[-1] + 1
    return "".join(out)


def _sides(lines: list[tuple[float, float]], width: float) -> tuple[float, float]:
    """The margins of the text. When few lines reach one, it is taken to be as wide as the other. Short lines of one
    length can look like a margin, so none is taken to be much wider than the other."""
    left, right = min(a for a, _ in lines), max(b for _, b in lines)
    if sum(b > right - 3 for _, b in lines) < 3:
        right = max(right, width - left)
    if sum(a < left + 3 for a, _ in lines) < 3:
        left = min(left, width - right)
    return min(left, width - right + 36), max(right, width - left - 36)


def _cells(chars: list[dict]) -> tuple[list[str], list[dict]]:
    """The letters of a line from left to right, each with the signs above it, and the spaces between words."""
    marks, letters = [], []
    for c in sorted(chars, key=lambda c: (c["x0"], c["x1"])):
        if all(unicodedata.combining(x) for x in c["text"]):
            marks.append(c)
        elif c["x1"] - c["x0"] > 0.02:  # a sign without width is a mark under a wrong name
            letters.append(c)
    texts = [c["text"] for c in letters]
    for n in range(len(texts) - 1):  # LibreOffice names the joined "Th" of "Theory" "The" and writes the "e" again
        if texts[n] == "The" and texts[n + 1][0] == "e":
            texts[n] = "Th"
    for m in marks:
        if letters:
            middle = (m["x0"] + m["x1"]) / 2
            near = min(range(len(letters)), key=lambda n: abs((letters[n]["x0"] + letters[n]["x1"]) / 2 - middle))
            texts[near] += m["text"]
    out, places = [], []
    word = 0.22 if sum(t == " " for t in texts) * 15 < len(texts) else 0.7  # a file that writes its spaces needs no guess
    for n, (text, c) in enumerate(zip(texts, letters, strict=True)):
        if n:
            gap = c["x0"] - letters[n - 1]["x1"]
            if gap > 2.5 * c["size"]:
                out.append("\t"), places.append(c)
            elif gap > word * c["size"] and out[-1] != " " and text != " ":
                out.append(" "), places.append(c)
        if text == " " and out and out[-1] in " \t":
            continue
        out.append(text)
        places.append(c)
    return out, places


def _name_signs(pages: list[list[dict]]) -> list[list[dict]]:
    """The letters with the signs that are drawn on them, and without the drawings that have no name.

    LibreOffice names a letter after its first place in the file: every د is "دّ" when the first word was "يقدّر". The sign itself is drawn apart,
    without width and often without a name. So the first letter names the drawing, and only a letter that has the drawing has the sign.
    """
    under: list[tuple[dict, dict]] = []
    for chars in pages:
        letters = [c for c in chars if c["x1"] - c["x0"] > 0.02 and _kind(c["text"]) == "R"]
        for m in chars:
            if m["x1"] - m["x0"] <= 0.02 and not unicodedata.combining(m["text"][0]):
                near = [c for c in letters if abs(m["base"] - c["base"]) < c["size"] and c["x0"] - 0.15 * c["size"] <= m["x0"] <= c["x1"]]
                if near:
                    under.append((m, min(near, key=lambda c: abs(c["x0"] - m["x0"]))))
    firsts: dict[tuple[str, str], int] = {}
    for c in [c for chars in pages for c in chars]:
        firsts.setdefault((c["fontname"], c["text"]), id(c))
    many = Counter(id(c) for _, c in under)
    said: dict[tuple[str, str], set[str]] = {}
    for m, c in under:
        signs = "".join(x for x in c["text"] if unicodedata.combining(x))
        if len(signs) == 1 and many[id(c)] == 1 and firsts[c["fontname"], c["text"]] == id(c):
            said.setdefault((m["fontname"], m["text"]), set()).add(signs)
    names = {k: next(iter(v)) for k, v in said.items() if len(v) == 1}
    drawn = {id(c): names[k] for m, c in under if (k := (m["fontname"], m["text"])) in names}
    borrowed = {(c["fontname"], c["text"]) for _, c in under if id(c) in drawn and any(map(unicodedata.combining, c["text"]))}
    for c in [c for chars in pages for c in chars]:
        if (c["fontname"], c["text"]) in borrowed and id(c) not in drawn:
            c["text"] = "".join(x for x in c["text"] if not unicodedata.combining(x))
        elif id(c) in drawn and not any(map(unicodedata.combining, c["text"])) and len(c["text"]) == 1:
            c["text"] += drawn[id(c)]
    return [[c for c in chars if not _nameless(c["text"])] for chars in pages]


def _nameless(text: str) -> bool:
    return text.startswith("(cid:") or "\ufffd" in text


def _group(chars: list[dict]) -> list[list[dict]]:
    """Letters that stand on one line, from the top. A small raised or lowered letter stays in its line."""
    lines: list[tuple[float, float, list[dict]]] = []
    for c in sorted(chars, key=lambda c: (-c["size"], c["base"])):
        for n, (base, size, own) in enumerate(lines):
            if abs(base - c["base"]) <= 0.4 * size:
                own.append(c)
                break
        else:
            lines.append((c["base"], c["size"], [c]))
    return [own for _, _, own in sorted(lines, key=lambda x: x[0])]


def _last_signs(text: str) -> str:
    """Arabic typed in a left-to-right paragraph has its last signs on the far right, so they were read first."""
    found = re.match(r"([.:؟?!،,؛;%)\]]+)\s*(?=[\u0621-\u064a])", text)
    if not found or any(c in found[1] and text.count(o) < text.count(c) for o, c in ("()", "[]")):
        return text
    return text[found.end() :] + found[1][::-1]


def _begins(x0: float, x1: float, box: tuple[float, float]) -> int:
    """1 when a line leans on the right side, -1 when on the left, 0 when it fills the width or stands in the middle."""
    left, right = x0 - box[0], box[1] - x1
    return 0 if abs(left - right) < 12 else 1 if left > right else -1


def _lines(chars: list[dict], page: int, box: tuple[float, float], from_right: bool, mirrored: bool) -> list[Line]:
    """box: the left and right side of the text or the cell. from_right: how the file as a whole is written."""
    out = []
    for own in _group(chars):
        cells, _ = _cells(own)
        while cells and cells[0] in " \t":
            cells.pop(0)
        while cells and cells[-1] in " \t":
            cells.pop()
        ink = [c for c in own if c["text"].strip()]
        if not cells or not ink:
            continue
        x0, x1 = min(c["x0"] for c in ink), max(c["x1"] for c in ink)
        kinds = [k for k in map(_kind, cells) if k in "LR"]
        lean = _begins(x0, x1, box)
        rtl = (lean > 0 or not lean and from_right) if "R" in kinds else from_right and not kinds and lean >= 0
        text = _in_order(cells, rtl, mirrored)
        back = kinds.count("R") * 2 > len(kinds)  # its words follow one another to the left
        side = sorted(ink, key=lambda c: -c["x1"] if back else c["x0"])
        spaces = [c for c in own if not c["text"].strip()]
        first = side[0]
        for a, b in zip(side, side[1:]):
            gap = a["x0"] - b["x1"] if back else b["x0"] - a["x1"]
            if gap > 0.22 * b["size"] or any(min(a["x0"], b["x0"]) < (s["x0"] + s["x1"]) / 2 < max(a["x1"], b["x1"]) for s in spaces if abs(s["x0"] - b["x0"]) < 3 * b["size"]):
                break
            first = b
        width = side[0]["x1"] - first["x0"] if back else first["x1"] - side[0]["x0"]
        strange = {"equation"} if any("math" in c["fontname"].lower() and not c["text"].isspace() for c in own) else set()
        text = _tidy(text).strip()
        out.append(Line(_last_signs(text) if rtl else text, x0, x1, min(c["top"] for c in ink),
                        max(c["bottom"] for c in ink), Counter(round(c["size"], 1) for c in ink).most_common(1)[0][0], width, rtl, page, strange))  # fmt: skip
    return [x for x in out if x.text]


# --- Lines to paragraphs


def _goes_on(a: Line, b: Line, left: float, right: float, gap: float) -> bool:
    """Whether b is the rest of a's paragraph: the first word of b had no room at the end of a."""
    if a.rtl != b.rtl or abs(a.size - b.size) > 0.6 or STARTS.match(b.text):
        return False
    if a.page == b.page and b.top - a.bottom > gap + 0.45 * a.size:
        return False
    room = a.x0 - left if a.rtl else right - a.x1
    return room < b.first + 0.35 * a.size


def _paragraphs(lines: list[Line], left: float, right: float) -> list[list[Line]]:
    gaps = [b.top - a.bottom for a, b in zip(lines, lines[1:]) if a.page == b.page and b.top - a.bottom > -0.5 * a.size]
    gap = max(min(gaps), 0) if gaps else 0
    out: list[list[Line]] = []
    for line in lines:
        if out and _goes_on(out[-1][-1], line, left, right, gap):
            out[-1].append(line)
        else:
            out.append([line])
    return out


def _joined(lines: list[Line], left: float, right: float) -> str:
    return "\n".join(" ".join(x.text for x in p) for p in _paragraphs(lines, left, right))


# --- Pages


def _colour(value) -> tuple[float, ...]:
    return tuple(v for v in value if isinstance(v, (int, float))) if isinstance(value, tuple) else ()


def _light(value) -> bool:
    c = _colour(value)
    return bool(c) and (max(c) <= 0.03 if len(c) == 4 else min(c) >= 0.97)


def _unseen(c: dict, dark: list[dict]) -> bool:
    if c["non_stroking_color"] == UNSEEN or c["size"] < 3.2:
        return True
    if not _light(c["non_stroking_color"]):
        return False
    x, y = (c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2
    return not any(r["x0"] <= x <= r["x1"] and r["top"] <= y <= r["bottom"] for r in dark)


def _steps(values: list[float]) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > 3:
            out.append(v)
    return out


def _place(steps: list[float], value: float) -> int:
    return min(range(len(steps)), key=lambda n: abs(steps[n] - value))


def _within(c: dict, box) -> bool:
    x, y = (c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _first_column(cells: list[str]) -> int:
    """How much a column looks like the first of its table: codes, numbers one after another, or names of fields."""
    cells = [c.translate(DIGITS).strip() for c in cells]
    numbers = [int(c.rstrip(".)-")) for c in cells if re.fullmatch(r"\d{1,2}[.)\-]?", c)]
    known = sum(bool(CODE.fullmatch(c) or NAMED.fullmatch(c.rstrip(".):")) or LABEL_CELL.fullmatch(c.lower())) for c in cells)
    return known + (len(numbers) if len(numbers) > 1 and numbers == list(range(1, len(numbers) + 1)) else 0)


def _from_right(rows: list[list[str]], from_right: bool) -> bool:
    """Whether the first column of a table with Arabic stands on the right."""
    left, right = _first_column([r[0] for r in rows]), _first_column([r[-1] for r in rows])
    return right > left if left != right else from_right


def _is_shade(o: dict) -> bool:
    """A filled area without a border. Word shades each paragraph of a cell by itself, which is not a cell."""
    return o["object_type"] == "rect" and o["width"] > 3 and o["height"] > 3 and not (o.get("stroke") and o.get("linewidth"))


def _find_tables(page) -> list:
    """Tables by their borders. Where a table has only shaded cells, by the shades."""
    ruled = [t for t in page.filter(lambda o: not _is_shade(o)).find_tables() if t.cells]
    shaded = [t for t in page.find_tables() if t.cells]
    free = [t for t in shaded if not any(t.bbox[1] < r.bbox[3] and r.bbox[1] < t.bbox[3] for r in ruled)]
    return ruled + [t for t in free if len({round(c[0]) for c in t.cells if c}) > 1]


def _table(found, chars: list[dict], page: int, from_right: bool, mirrored: bool) -> Table:
    boxes = [c for c in found.cells if c]
    xs, ys = _steps([v for b in boxes for v in (b[0], b[2])]), _steps([v for b in boxes for v in (b[1], b[3])])
    rows = [[""] * (len(xs) - 1) for _ in ys[1:]]
    kinds: list[set[str]] = [set() for _ in ys[1:]]
    for b in boxes:
        lines = _lines([c for c in chars if _within(c, b)], page, (b[0], b[2]), from_right, mirrored)
        text = _joined(lines, b[0] + 5, b[2] - 5)
        first, last = _place(ys, b[1]), _place(ys, b[3])
        for r in range(first, last):
            for col in range(_place(xs, b[0]), _place(xs, b[2])):
                rows[r][col] = text
        if first < len(kinds):
            kinds[first] |= {k for x in lines for k in x.kinds}
    words = [_kind(t) for r in rows for t in r]
    turned = len(xs) > 2 and words.count("R") >= words.count("L") and "R" in words and _from_right(rows, from_right)
    if turned:
        rows = [r[::-1] for r in rows]
    return Table(rows, xs, found.bbox[1], found.bbox[3], page, [page] * len(rows), kinds, turned)


def _furniture(pages: list[list], heights: list[float]) -> set[int]:
    """Headers, footers and page numbers. A line that looks like a question or has marks is never one of them."""
    out: set[int] = set()
    seen: dict[tuple[str, int], list] = {}
    for number, (items, height) in enumerate(zip(pages, heights, strict=True), 1):
        for x in items:
            if isinstance(x, Mark) or 0.13 * height < x.top and x.bottom < 0.88 * height:
                continue
            text = x.text if isinstance(x, Line) else "\n".join("\t".join(r) for r in x.rows)
            if isinstance(x, Line) and x.top > 0.88 * height and PAGE_NUMBER.fullmatch(text):
                out.add(id(x))
            if isinstance(x, Line) and re.search(r"\d", text) and re.match(r"\s*(?:Q|السؤال|س\s*\d|\d+\s*[.)])", text):
                continue
            seen.setdefault((re.sub(rf"(?<!\d)(?:{number}|{len(pages)})(?!\d)", "#", text), round(x.top / 6)), []).append(x)
    for same in seen.values():
        if len(same) >= 2 and 2 * len({x.page for x in same}) >= len(pages) - 1:
            out |= {id(x) for x in same}
    return out


def _columns(lines: list[Line], width: float) -> bool:
    """Two columns of text side by side, which would be read across."""
    middle = [x for x in lines if x.x0 < width * 0.45 and x.x1 > width * 0.55]
    split = [x for x in middle if "\t" in x.text and len(max(x.text.split("\t"), key=len)) > 25 and len(min(x.text.split("\t"), key=len)) > 12]
    return len(split) >= 6 and 2 * len(split) > len(lines)


def _put_together(a: Table, b: Table) -> bool:
    """The table goes on over the page: its rows join, without a repeated heading and with a split row made whole."""
    if len(a.edges) != len(b.edges) or any(abs(x - y) > 4 for x, y in zip(a.edges, b.edges, strict=True)):
        return False
    if a.turned != b.turned:  # each page was judged by its own words, but one table has one direction: that of its headings
        b.rows, b.turned = [r[::-1] for r in b.rows], a.turned
    again = bool(b.rows) and b.rows[0] == a.rows[0] and any(b.rows[0])
    rows, pages, kinds = b.rows[again:], b.pages[again:], b.kinds[again:]
    if rows and len(rows[0]) > 1 and not rows[0][0] and any(rows[0]) and a.rows[-1][0]:
        a.rows[-1] = [f"{x} {y}".strip() if x != y else x for x, y in zip(a.rows[-1], rows[0], strict=True)]
        a.kinds[-1] |= kinds[0]
        rows, pages, kinds = rows[1:], pages[1:], kinds[1:]
    a.rows += rows
    a.pages += pages
    a.kinds += kinds
    a.page, a.top, a.bottom, a.edges = b.page, b.top, b.bottom, b.edges
    return True


def _drawings(page, tables) -> list[Mark]:
    """Pictures, and drawings made of lines that are not rules or boxes."""
    whole = page.width * page.height
    out = [Mark("picture", i["top"], page.page_number) for i in page.images
           if i["width"] > 12 and i["height"] > 12 and (i["x1"] - i["x0"]) * (i["bottom"] - i["top"]) < 0.8 * whole]  # fmt: skip
    free = [c for c in (*page.curves, *(x for x in page.lines if x["width"] > 3 and x["height"] > 3)) if c["width"] > 3 and c["height"] > 3]
    if len(free) >= 3:
        out.append(Mark("picture", min(c["top"] for c in free), page.page_number))
    return out


def _read(path: Path) -> tuple[list[Line | Table | Mark], float, float]:
    """What stands in the file from top to bottom, the width of its pages, and the size of most of its letters."""
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) > MOST_PAGES:
            raise Unreadable(f"it has more than {MOST_PAGES} pages")
        raw = []
        lost = every = turned = arabic = latin = 0
        for page in pdf.pages:
            page = page.dedupe_chars(tolerance=0.6)
            chars = []
            for c in page.chars:
                if not c["upright"]:
                    turned += 1
                    continue  # a watermark across the page
                every += not c["text"].isspace()
                lost += _nameless(c["text"])
                m = c["matrix"]
                chars.append({**c, "base": page.height - m[5] if not page.rotation else c["bottom"]})
                kind = "N" if _nameless(c["text"]) else _kind(c["text"])
                arabic, latin = arabic + (kind == "R"), latin + (kind == "L")
            raw.append((page, chars))
        raw = [(page, chars) for (page, _), chars in zip(raw, _name_signs([chars for _, chars in raw]), strict=True)]
        if turned > every:
            raise Unreadable("its pages are turned on their side")
        if every < 30:
            raise Unreadable("it is a picture of the pages, without text")
        if lost > 0.15 * every:
            raise Unreadable("the letters in it are stored in a way that cannot be read")
        dark = [[r for r in p.rects if r.get("fill") and _colour(r["non_stroking_color"]) and not _light(r["non_stroking_color"])] for p, _ in raw]
        unseen = [[_unseen(c, d) for c in chars] for (_, chars), d in zip(raw, dark, strict=True)]
        if sum(map(sum, unseen)) > 0.8 * every:
            raise Unreadable("it is a scan: its text was put in by a machine and may be wrong")
        main = arabic > latin
        ink = [c for (_, chars), no in zip(raw, unseen, strict=True) for c, u in zip(chars, no, strict=True) if not u and c["text"].strip()]
        box = min(c["x0"] for c in ink), max(c["x1"] for c in ink)
        plain = [x for (p, chars), no in zip(raw, unseen, strict=True) for x in _lines([c for c, u in zip(chars, no, strict=True) if not u], p.page_number, box, main, False)]
        if len(wrong := [w for x in plain for w in WRONG_LETTER.findall(x.text)]) >= 3 and len(wrong) * 60 > sum(len(x.text.split()) for x in plain):
            raise Unreadable("the letters in it are stored in a way that cannot be read")
        lean = sum(_begins(x.x0, x.x1, box) for x in plain if _kind(x.text[len(x.text) // 2 :]) == "R")
        main = lean > 0 or main and not lean  # Arabic may be written from the left side, by mistake
        lines = [x for x in plain if re.search("[\u0621-\u064a]", x.text)]
        good, bad = (sum(len(re.findall(rule, x.text)) for x in lines) for rule in (r"\([^()]*\)", r"\)[^()]*\("))
        mirrored = bad > good
        pages, heights = [], []
        for (page, chars), no in zip(raw, unseen, strict=True):
            number = page.page_number
            seen = [c for c, u in zip(chars, no, strict=True) if not u]
            found = _find_tables(page)
            single = {id(t) for t in found if len(t.cells) == 1 and (
                t.bbox[3] - t.bbox[1] > 0.6 * page.height or any(o is not t and o.bbox[1] >= t.bbox[1] - 1 and o.bbox[3] <= t.bbox[3] + 1 for o in found))}  # fmt: skip
            found = [t for t in found if id(t) not in single and any(_within(c, t.bbox) and c["text"].strip() for c in seen)]
            items: list = [_table(t, [c for c in seen if _within(c, t.bbox)], number, main, mirrored) for t in found]
            own = _lines([c for c in seen if not any(_within(c, t.bbox) for t in found)], number, box, main, mirrored)
            if _columns(own, page.width):
                raise Unreadable("its text stands in two columns, which would be read in the wrong order")
            items += own + _drawings(page, found)
            hidden = [c for c, u in zip(chars, no, strict=True) if u]
            items += [Mark("hidden text", x.top, number, x.text) for x in _lines(hidden, number, box, main, mirrored)]
            pages.append(sorted(items, key=lambda x: x.top))
            heights.append(float(page.height))
    extra = _furniture(pages, heights)
    out: list[Line | Table | Mark] = []
    for x in (x for items in pages for x in items if id(x) not in extra):
        before = out[-1] if out else None
        if isinstance(x, Table) and isinstance(before, Table) and before.page == x.page - 1 and _put_together(before, x):
            continue
        out.append(x)
    return out, float(raw[0][0].width), Counter(round(c["size"], 1) for c in ink).most_common(1)[0][0]


def _flag(element, kinds) -> None:
    """The same signs that a Word file has for what is not text."""
    for kind in kinds:
        element.append(OxmlElement("m:oMath" if kind == "equation" else "w:drawing"))


def read_pdf(path: Path):
    """The file as a Word document in memory. Each block carries the page it stands on."""
    if Path(path).stat().st_size > MOST_BYTES:
        raise Unreadable("the file is too large")
    try:
        items, width, usual = _read(Path(path))
    except Unreadable:
        raise
    except Exception as e:  # the library raises many types for damaged files
        if own := next((a for a in e.args if isinstance(a, Unreadable)), None):  # it wraps ours too
            raise own from None
        locked = isinstance(e, PDFPasswordIncorrect) or any(isinstance(a, PDFPasswordIncorrect) for a in e.args)
        raise Unreadable("it is locked with a password" if locked else "the file cannot be opened as a PDF") from None
    doc = Document()
    lines = [x for x in items if isinstance(x, Line)]
    left, right = _sides([(x.x0, x.x1) for x in lines], width) if lines else (0, 0)

    def write(block: list[Line]) -> None:
        for part in _paragraphs(block, left, right):
            big = part[0].size >= usual * 1.2
            p = doc.add_paragraph(" ".join(x.text for x in part), style="Heading 1" if big else None)
            p._p.set("page", str(part[0].page))
            _flag(p._p, {k for x in part for k in x.kinds})

    block: list[Line] = []
    for x in items:
        if isinstance(x, Line):
            block.append(x)
            continue
        write(block)
        block = []
        if isinstance(x, Mark):
            p = doc.add_paragraph()
            if x.kind == "hidden text":
                p.add_run(x.text).font.hidden = True
            else:
                _flag(p._p, [x.kind])
            p._p.set("page", str(x.page))
            continue
        table = doc.add_table(rows=len(x.rows), cols=len(x.rows[0]))
        table._tbl.set("page", str(x.pages[0]))
        for tr, row, page, kinds in zip(table._tbl.tr_lst, x.rows, x.pages, x.kinds, strict=True):
            tr.set("page", str(page))
            for tc, text in zip(tr.tc_lst, row, strict=True):
                tc.p_lst[0].add_r().text = text
            _flag(tr.tc_lst[0].p_lst[0], kinds)
    write(block)
    return doc
