"""An answer sheet of bubbles: draw it for the printer, and read it again from a photo or a scan.

No model takes part: the ink in each bubble is measured. With Pillow only: the program is packed without OpenCV.
The sheet tells its own form in a strip of squares at the top, so nothing about it has to be remembered.
"""

from dataclasses import dataclass, replace
from functools import cache
from itertools import combinations
from math import atan2, hypot
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageMath

from .sheet import straight

WORDS = (  # drawn by packaging/words.py: line n of words.png is word n
    "الاسم",
    "الرقم الجامعي",
    "المقرر",
    "اكتب رقمك في المربعات، ثم ظلل تحت كل خانة رقمها",
    "ظلل الدائرة كاملة بقلم غامق",
    "دائرة واحدة لكل سؤال، وامسح الخطأ تماما",
    "لا تكتب على المربعات السوداء",
    "أ",
    "ب",
    "ج",
    "د",
    "هـ",
    "صح",
    "خطأ",
)
MOST, ROWS = 60, 20  # questions on a sheet, and in one column of it
PAGE = 210, 297  # everything here is in millimetres
ACROSS, DOWN = (14, 75, 135, 196), (14, 113, 193, 274)  # where the black squares stand: they find a bent sheet
CORNER, INNER = 8, 5  # the size of the four outer squares, and of the others
ROUND = 4.4  # across a bubble
STRIP, CELL = (81.8, 14), 3.3  # the first square of the strip, and the step
BITS = 15
TAG = 141.7, 14  # the first square of the tag: of which exam and version the sheet is. Without them there is none
CODES = 1024  # of exams, from 1
LETTERS = {"en": ("A", "B", "C", "D", "E"), "ar": (7, 8, 9, 10, 11)}


@dataclass(frozen=True)
class Form:
    questions: int
    options: int  # 2 is true or false
    digits: int = 9  # of the university number
    language: str = "ar"
    tag: int = 0  # the code of the exam, and CODES more on its second version

    def __post_init__(self):
        if not (1 <= self.questions <= MOST and 2 <= self.options <= 5 and 7 <= self.digits <= 10 and self.language in LETTERS and (self.tag == 0 or 0 < self.tag < 2 * CODES and self.tag % CODES)):
            raise ValueError("no such sheet")

    @property
    def bits(self) -> list[int]:
        value = (self.questions - 1) << 5 | (self.options - 2) << 3 | (self.digits - 7) << 1 | (self.language == "en")
        return _bits(value)

    @property
    def code(self) -> int:
        return self.tag % CODES

    @property
    def second(self) -> bool:
        return self.tag >= CODES

    @property
    def number(self) -> list[list[tuple[float, float]]]:
        """The place of each digit 0 to 9, for each place of the number from the left."""
        return [[(19.75 + 5.5 * n, 50 + 6 * d) for d in range(10)] for n in range(self.digits)]

    @property
    def answers(self) -> list[list[tuple[float, float]]]:
        """The place of each choice, the first letter first. In Arabic everything goes from the right."""
        found = []
        for q in range(self.questions):
            column, row = divmod(q, ROWS)
            y = 123 + 7 * row + (7 if row >= ROWS / 2 else 0)
            left = [28 + 61 * column + 8 * n for n in range(self.options)]
            found.append([(210 - x if self.language == "ar" else x, y) for x in left])
        return found


def _check(value: int) -> int:
    """Four more bits. One wrong square, or two beside each other, never make another right sheet."""
    rest = value << 4
    for n in range(14, 3, -1):
        if rest >> n & 1:
            rest ^= 0b10011 << n - 4
    return rest


def _bits(value: int) -> list[int]:
    return [value << 4 >> n & 1 | _check(value) >> n & 1 for n in range(BITS - 1, -1, -1)]


def _tag_of(bits: list[int]) -> int | None:
    """0: none. A tag has three squares or more, so a single dark place is a stray mark."""
    if sum(bits) < 2:
        return 0
    whole = int("".join(map(str, bits)), 2)
    return whole >> 4 if _check(whole >> 4) == whole & 15 and (whole >> 4) % CODES else None


def form_of(bits: list[int]) -> Form | None:
    whole = int("".join(map(str, bits)), 2)
    value = whole >> 4
    if _check(value) != whole & 15:
        return None
    try:
        return Form((value >> 5) + 1, (value >> 3 & 3) + 2, (value >> 1 & 3) + 7, "en" if value & 1 else "ar")
    except ValueError:
        return None


@cache
def _words() -> Image.Image:
    with Image.open(Path(__file__).parent / "words.png") as words:
        return words.convert("L")


def draw(form: Form, dots: int = 12) -> Image.Image:
    """The sheet, with so many dots to the millimetre. 12 is what printers do."""
    page = Image.new("L", (PAGE[0] * dots, PAGE[1] * dots), 255)
    pen, english = ImageDraw.Draw(page), form.language == "en"

    def box(x: float, y: float, size: float, **how) -> None:
        pen.rectangle([(x - size / 2) * dots, (y - size / 2) * dots, (x + size / 2) * dots - 1, (y + size / 2) * dots - 1], **how)

    def text(x: float, y: float, said: str | int, high: float, anchor: str = "m") -> None:
        """A number stands for an Arabic word. anchor: where x is in it, l, m or r."""
        if isinstance(said, str):
            pen.text((x * dots, y * dots), said, 0, ImageFont.load_default(high * dots), anchor=f"{anchor}m")
            return
        line = _words().crop((0, 90 * said, _words().width, 90 * said + 90))
        ink = line.point(lambda v: 255 - v).getbbox()
        line = line.crop((ink[0], 0, ink[2], 90) if anchor != "m" else ink)
        scale = high * dots / 56
        line = line.resize((max(1, round(line.width * scale)), max(1, round(line.height * scale))), Image.LANCZOS)
        page.paste(line, (round(x * dots - line.width * {"l": 0, "m": 0.5, "r": 1}[anchor]), round(y * dots - line.height / 2)))

    def bubble(x: float, y: float, said: str | int, high: float) -> None:
        r = ROUND / 2
        pen.ellipse([(x - r) * dots, (y - r) * dots, (x + r) * dots, (y + r) * dots], outline=0, width=max(1, round(0.25 * dots)))
        text(x, y, said, high)

    for i, x in enumerate(ACROSS):
        for j, y in enumerate(DOWN):
            box(x, y, CORNER if i in (0, 3) and j in (0, 3) else INNER, fill=0)
    for n, bit in enumerate(form.bits):
        if bit:
            box(STRIP[0] + CELL * n, STRIP[1], CELL - 0.3, fill=0)
    if form.tag:
        for n, bit in enumerate(_bits(form.tag)):
            if bit:
                box(TAG[0] + CELL * n, TAG[1], CELL - 0.3, fill=0)
        box(141, 23, 8, outline=0, width=max(1, dots // 4))
        text(141, 23, LETTERS[form.language][form.second], 5)

    about = ("Name", "Course") if english else (0, 2)
    for n, said in enumerate(about):
        y = 32 + 13 * n
        if english:
            text(84, y, said, 4, "l")
            pen.line([104 * dots, (y + 2) * dots, 192 * dots, (y + 2) * dots], 0, max(1, dots // 4))
        else:
            text(194, y, said, 4, "r")
            pen.line([84 * dots, (y + 2) * dots, 174 * dots, (y + 2) * dots], 0, max(1, dots // 4))
    rules = ("Write your number in the squares, then fill its digit under each one.", "Fill the whole circle with a dark pen or pencil.",
             "One circle for each question. Erase a mistake fully.", "Do not write on the black squares.") if english else (3, 4, 5, 6)  # fmt: skip
    for n, said in enumerate(rules):
        text(84 if english else 194, 64 + 9 * n, said, 3.4, "l" if english else "r")
    text(19.75 + 5.5 * (form.digits - 1) / 2, 30, "University number" if english else 1, 4)
    for place in form.number:
        box(place[0][0], 41, 5.5, outline=0, width=max(1, dots // 4))
        for digit, (x, y) in enumerate(place):
            bubble(x, y, str(digit), 2.6)
    said = (LETTERS["en"][: form.options] if form.options > 2 else ("T", "F")) if english else LETTERS["ar"][: form.options] if form.options > 2 else (12, 13)
    for n, choices in enumerate(form.answers, 1):
        text(choices[0][0] + (-7 if english else 7), choices[0][1], str(n), 3.4)
        for (x, y), letter in zip(choices, said, strict=True):
            bubble(x, y, letter, 2.6 if form.options > 2 else (2.6 if english else 1.7))
    return page


def print_sheet(form: Form, path: Path, key: list[int] | None = None) -> None:
    """key: with the right answers filled in, to be read beside the sheets of the students."""
    page = draw(form)
    for (x, y), dots in [(choices[k], 12) for choices, k in zip(form.answers, key or [], strict=False)]:
        r = ROUND / 2
        ImageDraw.Draw(page).ellipse([(x - r) * dots, (y - r) * dots, (x + r) * dots, (y + r) * dots], fill=0)
    page.point(lambda v: 255 if v > 128 else 0).convert("1").save(path, "PDF", resolution=12 * 25.4)


# --- Reading. What is not clear is "?", never a guess

SCALE = 6  # dots to the millimetre of the straight page that is measured
SMALL = 1100  # the squares are looked for in a picture of this size
FILLED, FAINT = 0.42, 0.16  # of the way from an empty bubble to the black of the squares
SECOND = 0.45  # another bubble with more than this share of the fullest one: not clear which is meant

Point = tuple[float, float]


class NoSheet(Exception):
    """why: corners (the four corner squares are not seen), or strip (the strip of squares at the top is not clear)."""

    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


@dataclass
class Reading:
    form: Form
    number: str  # with ? for a digit that is not clear, and _ for an empty one
    answers: list[int | None]  # the place of the choice; None: see marks
    marks: list[str]  # clear, empty, or unclear
    page: Image.Image  # the sheet, straight, for the instructor to look at


def _ink(photo: Image.Image, reach: int) -> Image.Image:
    """0 for the paper to 255 for black, whatever the light on the page. reach: more than anything black on it is wide."""
    step = max(1, reach // 8)
    small = photo.resize((max(1, photo.width // step), max(1, photo.height // step)), Image.BOX)
    size = 2 * (reach // step // 2) + 1
    paper = small.filter(ImageFilter.MaxFilter(size)).filter(ImageFilter.GaussianBlur(size / 3)).resize(photo.size, Image.BILINEAR)
    return ImageMath.lambda_eval(lambda m: m["convert"](m["max"](255 - m["a"] * 255 / (m["b"] + 1), 0), "L"), a=photo.convert("F"), b=paper.convert("F"))


def _squares(ink: Image.Image, least: float, most: float) -> list[tuple[int, float, float]]:
    """The solid black parts that are as wide as they are high, however they are turned: how large, and where."""
    width, height = ink.size
    left = bytearray(ink.point(lambda v: v > 110 and 1).tobytes())
    found = []
    start = left.find(1)
    while start >= 0:
        left[start] = 0
        part, at = [start], 0
        while at < len(part):
            here = part[at]
            at += 1
            x = here % width
            for near in (here - 1 if x else -1, here + 1 if x < width - 1 else -1, here - width, here + width):
                if 0 <= near < width * height and left[near]:
                    left[near] = 0
                    part.append(near)
        n = len(part)
        if least <= n <= most:
            xs, ys = [p % width for p in part], [p // width for p in part]
            x, y = sum(xs) / n, sum(ys) / n
            spread = (sum(v * v for v in xs) + sum(v * v for v in ys)) / n - x * x - y * y
            if spread < 0.22 * n:  # 0.167 for a square, more for anything long, thin or hollow
                found.append((n, x + 0.5, y + 0.5))
        start = left.find(1, start + 1)
    return found


def _through(eight: list[float], x: float, y: float) -> Point:
    a, b, c, d, e, f, g, h = eight
    under = g * x + h * y + 1
    return (a * x + b * y + c) / under, (d * x + e * y + f) / under


def _around(four: tuple[Point, ...]) -> list[Point] | None:
    """Clockwise as seen, or None where one lies between the others or the shape is no page."""
    x, y = sum(p[0] for p in four) / 4, sum(p[1] for p in four) / 4
    corners = sorted(four, key=lambda p: atan2(p[1] - y, p[0] - x))
    turns, sides = [], []
    for n in range(4):
        a, b, c = corners[n - 1], corners[n], corners[(n + 1) % 4]
        one, two = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        long = hypot(*one) * hypot(*two)
        turns.append((one[0] * two[1] - one[1] * two[0]) / long if long else 0)
        sides.append(hypot(*two))
    if min(turns) < 0.7 or max(sides[0], sides[2]) > 1.7 * min(sides[0], sides[2]) or max(sides[1], sides[3]) > 1.7 * min(sides[1], sides[3]):
        return None
    return corners


def _find(photo: Image.Image) -> list[float]:
    """From a place on the sheet, counted from the first corner square, to its place in the photo."""
    scale = min(1.0, SMALL / max(photo.size))
    small = photo.resize((round(photo.width * scale), round(photo.height * scale)), Image.BOX) if scale < 1 else photo
    ink = _ink(small, max(small.size) // 16)
    dark = ink.filter(ImageFilter.BoxBlur(2)).load()
    size = max(small.size)
    squares = sorted(_squares(ink, (size / 100) ** 2, (size / 18) ** 2), reverse=True)[:16]
    width, height = ACROSS[-1] - ACROSS[0], DOWN[-1] - DOWN[0]
    best, found = 0, None
    for four in combinations(squares, 4):
        if four[0][0] > 4 * four[3][0] or not (corners := _around(tuple(s[1:] for s in four))):
            continue
        for turn in range(4):
            way = straight(width, height, *corners[turn:], *corners[:turn])
            hits = 0
            for x in ACROSS:
                for y in DOWN:
                    if x in (ACROSS[0], ACROSS[-1]) and y in (DOWN[0], DOWN[-1]):
                        continue
                    places = [_through(way, x - ACROSS[0] + dx, y - DOWN[0] + dy) for dx, dy in ((0, 0), (0, 5.5), (0, -5.5))]
                    if all(0 <= u < small.width and 0 <= v < small.height for u, v in places):
                        black, above, below = (dark[int(u), int(v)] for u, v in places)
                        hits += black > 90 and max(above, below) < 0.6 * black
            if hits > best:
                best, found = hits, way
    if best < 7:  # of 12
        raise NoSheet("corners")
    a, b, c, d, e, f, g, h = found
    return [a / scale, b / scale, c / scale, d / scale, e / scale, f / scale, g, h]


@dataclass
class _Flat:
    """The straight page, and how black it is around each place on it."""

    page: Image.Image
    ink: Image.Image
    moved: list[list[Point]]  # where each square really is, from where it should be
    black: float

    def at(self, x: float, y: float) -> float:
        """From 0 for paper to 1 for the black of the squares. A bent page moves things: the squares around tell how far."""
        i, j = max(0, sum(x >= v for v in ACROSS[1:-1])), max(0, sum(y >= v for v in DOWN[1:-1]))
        u = min(1.0, max(0.0, (x - ACROSS[i]) / (ACROSS[i + 1] - ACROSS[i])))
        v = min(1.0, max(0.0, (y - DOWN[j]) / (DOWN[j + 1] - DOWN[j])))
        near = [(self.moved[i][j], (1 - u) * (1 - v)), (self.moved[i + 1][j], u * (1 - v)),
                (self.moved[i][j + 1], (1 - u) * v), (self.moved[i + 1][j + 1], u * v)]  # fmt: skip
        dx, dy = (sum(m[k] * share for m, share in near) for k in (0, 1))
        place = min(self.ink.width - 1, max(0, round((x + dx) * SCALE))), min(self.ink.height - 1, max(0, round((y + dy) * SCALE)))
        return self.ink.getpixel(place) / 255 / self.black


def _flat(photo: Image.Image) -> _Flat:
    way = _find(photo)
    (wide, high), (left, top) = PAGE, (ACROSS[0], DOWN[0])
    corners = [_through(way, x - left, y - top) for x, y in ((0, 0), (wide, 0), (wide, high), (0, high))]
    size = wide * SCALE, high * SCALE
    page = photo.transform(size, Image.PERSPECTIVE, straight(*size, *corners), Image.BICUBIC, fillcolor=255)
    ink = _ink(page, 14 * SCALE)
    moved: list[list[Point | None]] = []
    for i, x in enumerate(ACROSS):
        moved.append([])
        for j, y in enumerate(DOWN):
            side = CORNER if i in (0, 3) and j in (0, 3) else INNER
            box = [round(v * SCALE) for v in (x - side - 1, y - side, x + side + 1, y + side)]
            seen = _squares(ink.crop(box), 0.55 * (side * SCALE) ** 2, 1.5 * (side * SCALE) ** 2)
            near = min(((u / SCALE + box[0] / SCALE - x, v / SCALE + box[1] / SCALE - y) for _, u, v in seen), key=lambda m: hypot(*m), default=None)
            moved[i].append(near)
    known = [(i, j, m) for i, line in enumerate(moved) for j, m in enumerate(line) if m]
    if len(known) < 11:
        raise NoSheet("corners")
    for i, line in enumerate(moved):
        for j, m in enumerate(line):
            if m is None:  # covered: as its neighbours
                close = sorted(known, key=lambda k: hypot(k[0] - i, k[1] - j))[:3]
                line[j] = sum(k[2][0] for k in close) / 3, sum(k[2][1] for k in close) / 3
    flat = _Flat(page, ink.filter(ImageFilter.BoxBlur(round(1.25 * SCALE))), moved, 1.0)
    flat.black = max(0.2, sorted(flat.at(ACROSS[i], DOWN[j]) for i, j, _ in known)[len(known) // 2])
    return flat


@cache
def _empty(form: Form) -> dict[Point, float]:
    """How dark each bubble is before anyone fills it: its letter and its line count too."""
    ink = Image.eval(draw(form, SCALE), lambda v: 255 - v).filter(ImageFilter.BoxBlur(round(1.25 * SCALE)))
    return {(x, y): ink.getpixel((round(x * SCALE), round(y * SCALE))) / 255 for line in (*form.number, *form.answers) for x, y in line}


def _choose(fills: list[float], filled: float) -> tuple[int | None, str]:
    first, *rest = sorted(range(len(fills)), key=lambda n: -fills[n])
    if fills[first] < FAINT:
        return None, "empty"
    if fills[first] < filled or fills[rest[0]] > SECOND * fills[first]:
        return None, "unclear"
    return first, "clear"


def fills(photo: Image.Image) -> tuple[Form, list[list[float]], list[list[float]], Image.Image]:
    """How far each bubble is filled: those of the number, and those of the answers."""
    flat = _flat(photo)
    strip = [flat.at(STRIP[0] + CELL * n, STRIP[1]) for n in range(BITS)]
    form = form_of([int(v > 0.5) for v in strip])
    if form is None:
        raise NoSheet("strip")
    tag = _tag_of([int(flat.at(TAG[0] + CELL * n, TAG[1]) > 0.5) for n in range(BITS)])
    if tag is None:
        raise NoSheet("strip")
    form = replace(form, tag=tag)
    empty = _empty(form)
    number, answers = ([[(flat.at(*p) - empty[p]) / (1 - empty[p]) for p in line] for line in part] for part in (form.number, form.answers))
    return form, number, answers, flat.page


def read(photo: Image.Image) -> Reading:
    """photo: upright or not, grey. NoSheet: it cannot be read."""
    form, number, answers, page = fills(photo)
    usual = sorted(top for line in (*number, *answers) if (top := max(line)) > FAINT)
    filled = min(FILLED, 0.6 * usual[len(usual) // 2]) if usual else FILLED  # a light pencil is as good as a dark one
    digits = [_choose(line, filled) for line in number]
    chosen = [_choose(line, filled) for line in answers]
    said = "".join("_" if how == "empty" else "?" if n is None else str(n) for n, how in digits)
    return Reading(form, said, [n for n, _ in chosen], [how for _, how in chosen], page)
