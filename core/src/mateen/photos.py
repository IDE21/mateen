"""Mark boxes to print, and reading the marks back from photos of them.

The box carries a random student code, never a name. A mark that is not clear stays empty.
Nothing read here counts until the instructor has checked each paper in the Photos sheet.
"""

import hashlib
import io
import re
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
from docx import Document
from docx.shared import Cm
from openpyxl.drawing.image import Image as Picture
from openpyxl.styles import Alignment, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from PIL import Image

from .files import open_book
from .inputs import CHECKED_COLUMN, PHOTOS, blank, header, number, plain, total_heading
from .matrix import fit_page, put
from .model import ABSENT, EXCUSED, Assessment, Course, InputError, Item
from .words import SHEETS, away, marks_sheet, state

CELL, HEAD, MARK = 230, 60, 150  # the reader was trained on cells of this shape
HEIGHT = HEAD + MARK
SIDE = HEIGHT  # square first cell for the code
LINE = 3
MOST = 40  # largest mark the reader was trained on
SURE = 0.9
LONGEST = 2600  # pixels; larger photos are reduced first
IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
TITLES = ("student_key", "Assessment", "Photo", "Marks read", "Look at", "Checked (yes)", "Reader")
READ, ISSUE, CHECKED, READER = 4, 5, CHECKED_COLUMN, 7
LOOK = PatternFill("solid", fgColor="FFE699")


class Paper(NamedTuple):
    key: str
    marks: list[Fraction | None]  # one per question, then the total written on the paper
    picture: np.ndarray


def _parts(course: Course, name: str) -> tuple[Assessment, list[Item]]:
    found = next((a for a in course.assessments if a.id == name), None)
    if found is None:
        known = ", ".join(a.id for a in course.assessments)
        raise InputError([f'assessment "{name}" is not in the course file. Use one of: {known}.'])
    items = [i for i in course.items if i.assessment == name]
    if sum(i.max for i in items) > MOST:
        raise InputError([f'"{found.name}" is out of more than {MOST} marks. Enter it in Excel.'])
    return found, items


def _print_id(course: Course, name: str) -> str:
    """Ties a printed box to its questions, so an old box is not read with new ones."""
    _, items = _parts(course, name)
    return hashlib.sha256(repr([name, *((i.id, str(i.max)) for i in items)]).encode()).hexdigest()[:8]


def draw_box(course: Course, name: str, key: str) -> np.ndarray:
    _, items = _parts(course, name)
    tops = [i.max for i in items]
    texts = [f"Q{n} / {plain(t)}" for n, t in enumerate(tops, 1)] + [f"Total / {plain(sum(tops))}"]
    box = np.full((HEIGHT, SIDE + CELL * len(texts), 3), 255, np.uint8)
    code = cv2.QRCodeEncoder.create().encode(f"MATEEN:{key}:{_print_id(course, name)}")
    size = code.shape[0] * ((SIDE - 24) // code.shape[0])
    at = (SIDE - size) // 2
    code = cv2.resize(code, (size, size), interpolation=cv2.INTER_NEAREST)
    box[at : at + size, at : at + size] = code[..., None]
    for n, text in enumerate(texts):
        x = SIDE + n * CELL
        (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)
        cv2.putText(box, text, (x + (CELL - w) // 2, (HEAD + h) // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2, cv2.LINE_AA)  # fmt: skip
        cv2.line(box, (x, 0), (x, HEIGHT), (0, 0, 0), LINE)
    cv2.line(box, (SIDE, HEAD), (box.shape[1], HEAD), (0, 0, 0), LINE)
    cv2.rectangle(box, (1, 1), (box.shape[1] - 2, HEIGHT - 2), (0, 0, 0), LINE)
    return box


def _open(path: Path):
    try:
        wb = open_book(path)
    except Exception:  # openpyxl raises many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as an .xlsx workbook."]) from None
    if not marks_sheet(wb.sheetnames):
        raise InputError([f'{path.name}: sheet "{SHEETS[0]}" is missing.'])
    return wb


def _students(ws, columns: dict[str, int], file: str) -> dict[str, int]:
    """Row of each active student who has a code."""
    rows, problems = {}, []
    for cells in ws.iter_rows(min_row=2):
        key, status = cells[columns["student_key"]].value, cells[columns["status"]].value
        if blank(key) or not state(status) == "active":
            continue
        key = str(key).strip()
        if key in rows:
            problems.append(f"{file} {ws.title}!A{cells[0].row}: same student_key as row {rows[key]}.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", key):
            problems.append(f"{file} {ws.title}!A{cells[0].row}: use a code of English letters and digits.")
        rows[key] = cells[0].row
    if not rows:
        problems.append(f"{file}: sheet {ws.title} has no active students.")
    if problems:
        raise InputError(problems)
    return rows


def write_boxes(path: Path, entry: Path, course: Course, name: str) -> int:
    """A Word file with one box per student. It shows names, so it stays with the instructor."""
    assessment, _ = _parts(course, name)
    wb = _open(entry)
    ws = wb[marks_sheet(wb.sheetnames)]
    columns = header(next(ws.iter_rows(max_row=1)), course, entry.name)
    rows = _students(ws, columns, entry.name)
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(1.5)
    for key, row in rows.items():
        who = [ws.cell(row, columns[h] + 1).value for h in ("student_id", "name") if h in columns]
        text = "   ".join([key, assessment.name, *(str(w) for w in who if not blank(w))])
        line = doc.add_paragraph(text)
        line.paragraph_format.keep_with_next = True
        line.paragraph_format.space_after = Cm(0.4)
        # A white edge keeps printers from cutting the outline, which the photo reader needs.
        box = cv2.copyMakeBorder(draw_box(course, name, key), 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=(255,) * 3)
        _, png = cv2.imencode(".png", box)
        doc.add_picture(io.BytesIO(png.tobytes()), width=Cm(17.8))
        doc.paragraphs[-1].paragraph_format.space_after = Cm(0.9)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as f:
        doc.save(f)
    return len(rows)


def _straighten(photo: np.ndarray, contour: np.ndarray, columns: int) -> np.ndarray:
    points = contour[:, 0, :].astype(np.float32)
    total, across = points.sum(1), points[:, 0] - points[:, 1]
    corners = points[[total.argmin(), across.argmax(), total.argmax(), across.argmin()]]
    w = SIDE + CELL * columns
    target = np.float32([[0, 0], [w, 0], [w, HEIGHT], [0, HEIGHT]])
    return cv2.warpPerspective(
        photo, cv2.getPerspectiveTransform(corners, target), (w, HEIGHT), flags=cv2.INTER_CUBIC
    )


def _candidates(photo: np.ndarray, columns: int):
    """Outlines that hold about as many cells as the printed box."""
    grey = cv2.GaussianBlur(cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    window = max(31, photo.shape[1] // 40 | 1)
    ink = cv2.adaptiveThreshold(grey, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, window, 8)
    outlines, tree = cv2.findContours(ink, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    for n, outline in enumerate(outlines):
        _, _, w, h = cv2.boundingRect(outline)
        if tree[0][n][3] != -1 or w < 60 * (columns + 1):
            continue
        cells, child = 0, tree[0][n][2]
        while child != -1:
            cells += cv2.contourArea(outlines[child]) > w * h / (8 * (columns + 1))
            child = tree[0][child][0]
        if cells > columns:
            yield outline


def find_boxes(photo: np.ndarray, course: Course, name: str) -> tuple[list[tuple[str, np.ndarray]], int]:
    """(code, straightened box) for each box of this assessment, and how many were for another."""
    columns, wanted = len(_parts(course, name)[1]) + 1, _print_id(course, name)
    scale = LONGEST / max(photo.shape[:2])
    if scale < 1:
        photo = cv2.resize(photo, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    for turn in range(4):  # the code can only be read the right way for its place in the box
        turned = np.ascontiguousarray(np.rot90(photo, turn))
        found, other = [], 0
        for outline in _candidates(turned, columns):
            box = _straighten(turned, outline, columns)
            match = _code(box[4 : HEIGHT - 4, 4 : SIDE - 4])
            if not match:
                continue
            if match[2] == wanted:
                found.append((match[1], box))
            else:
                other += 1
        if found or other:
            return found, other
    return [], 0


def _code(corner: np.ndarray) -> re.Match | None:
    """Several tries, because the code is small when the exam has many questions."""
    large = cv2.resize(corner, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    tries = (
        lambda: large,
        lambda: cv2.addWeighted(large, 2.5, cv2.GaussianBlur(large, (0, 0), 8), -1.5, 0),  # sharper
        lambda: cv2.resize(corner, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC),
        lambda: cv2.resize(corner, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC),
    )
    for image in tries:
        text, points, _ = cv2.QRCodeDetector().detectAndDecode(image())
        match = re.fullmatch(r"MATEEN:([A-Za-z0-9_-]+):([0-9a-f]{8})", text)
        if match:
            return match if _upright(points) else None
    return None


def _upright(points: np.ndarray) -> bool:
    """The decoder reads a code at any angle; its first corner says which way up the box is."""
    p = points.reshape(-1, 2)
    return bool(p[0].sum() == p.sum(1).min())


def _prepare(cell: np.ndarray) -> np.ndarray:
    """Ink on black with the light evened out, exactly as in training."""
    image = Image.fromarray(cv2.cvtColor(cell, cv2.COLOR_BGR2RGB)).convert("L")
    paper = cv2.dilate(np.asarray(image), np.ones((9, 9), np.uint8))
    paper = Image.fromarray(cv2.dilate(np.asarray(Image.fromarray(paper).resize((23, 15))), np.ones((5, 5), np.uint8)))
    paper = np.asarray(paper.resize(image.size, Image.Resampling.BICUBIC)).astype(np.float32)
    ink = (1 - np.asarray(image).astype(np.float32) / np.maximum(paper, 1)).clip(0, 1)
    ink = (ink / max(0.3, np.percentile(ink, 99.5))).clip(0, 1)
    return np.asarray(Image.fromarray((ink * 255).astype(np.uint8)).resize((100, 64), Image.Resampling.LANCZOS))


def choose(scores: np.ndarray, digits: str, top: Fraction) -> Fraction | None:
    """The one allowed mark the reader is sure of. scores: 4 places by 22 signs.

    Signs 0-9 are Arabic-Indic, 10-19 Western, 20 the decimal point, 21 nothing.
    """
    scores = scores.astype(np.float64).copy()
    scores[:, slice(10, 20) if digits == "arabic" else slice(0, 10)] = -np.inf
    scores -= scores.max(1, keepdims=True)
    share = np.exp(scores)
    share /= share.sum(1, keepdims=True)
    first = 0 if digits == "arabic" else 10
    best, chance = None, 0.0
    for half in range(int(2 * top) + 1):
        value = Fraction(half, 2)
        signs = [20 if c == "." else first + int(c) for c in plain(value)]
        p = float(np.prod([share[n, s] for n, s in enumerate(signs + [21] * (4 - len(signs)))]))
        if p > chance:
            best, chance = value, p
    return best if chance >= SURE else None


class Reader:
    """The small trained file that reads one cell. It runs on this computer."""

    def __init__(self, path: Path):
        path = Path(path)
        try:
            data = path.read_bytes()
            self.net = cv2.dnn.readNetFromONNX(np.frombuffer(data, np.uint8))
            self.net.setInput(np.zeros((1, 1, 64, 100), np.float32))
            size = self.net.forward().size
        except (OSError, cv2.error):
            raise InputError([f"{path.name}: the mark reader file cannot be opened."]) from None
        if size != 4 * 22:
            raise InputError([f"{path.name}: this file does not read marks. Choose the mark reader file."])
        self.name, self.digest = path.name, hashlib.sha256(data).hexdigest()

    def read(self, cells: list[np.ndarray], digits: str, tops: list[Fraction]) -> list[Fraction | None]:
        batch = np.stack([_prepare(c) for c in cells]).astype(np.float32)[:, None] / 255
        self.net.setInput(batch)
        scores = self.net.forward().reshape(len(cells), 4, 22)
        return [choose(s, digits, t) for s, t in zip(scores, tops, strict=True)]


def _scan(folder: Path, course: Course, name: str, reader, digits: str) -> tuple[list[Paper], list[str]]:
    _, items = _parts(course, name)
    tops = [i.max for i in items]
    tops.append(sum(tops))
    inside = sorted(p for p in folder.iterdir() if p.is_file() and p.name[0] != ".") if folder.is_dir() else []
    files = [p for p in inside if p.suffix.lower() in IMAGES]
    skipped = ", ".join(p.name for p in inside if p not in files)
    advice = "Save photos as JPG. An iPhone saves HEIC unless its camera format is set to Most Compatible."
    if not files:
        raise InputError([f"{folder.name}: no JPG or PNG photos were found. {advice if skipped else ''}".strip()])
    papers, notes = [], [f"not read: {skipped}. {advice}"] if skipped else []
    for file in files:
        photo = cv2.imdecode(np.fromfile(file, np.uint8), cv2.IMREAD_COLOR) if file.stat().st_size else None
        if photo is None:
            notes.append(f"{file.name}: the photo cannot be opened. Save it as JPG.")
            continue
        found, other = find_boxes(photo, course, name)
        if other:
            raise InputError(
                [f"{file.name}: this box was printed for another assessment or an earlier course file."]
            )
        if not found:
            notes.append(f"{file.name}: no mark box was found. Take it again, closer and in better light.")
        for key, box in found:
            cells = [box[HEAD:, SIDE + n * CELL : SIDE + (n + 1) * CELL] for n in range(len(tops))]
            papers.append(Paper(key, reader.read(cells, digits, tops), box[:, SIDE:]))
    return papers, notes


def _shown(value) -> str:
    return "?" if value is None else value if isinstance(value, str) else plain(value)


def _review_sheet(wb):
    if PHOTOS in wb.sheetnames:
        return wb[PHOTOS]
    ws = wb.create_sheet(PHOTOS)
    for col, (text, width) in enumerate(zip(TITLES, (13, 16, 74, 26, 46, 15, 18), strict=True), 1):
        put(ws, 1, col, text, head=True)
        ws.column_dimensions[ws.cell(1, col).column_letter].width = width
    ws.freeze_panes = "A2"
    rule = DataValidation(type="list", formula1='"yes"', allow_blank=True)
    letter = ws.cell(1, CHECKED).column_letter
    rule.add(f"{letter}2:{letter}2000")
    ws.add_data_validation(rule)
    fit_page(ws)
    return ws


def read_photos(entry: Path, course: Course, name: str, folder: Path, reader, digits: str, out: Path) -> list[str]:
    """Copy the entry sheet with the marks filled in, and a Photos sheet to check them against."""
    entry, folder, out = Path(entry), Path(folder), Path(out)
    if out.exists():
        raise FileExistsError
    assessment, items = _parts(course, name)
    wb = _open(entry)
    ws = wb[marks_sheet(wb.sheetnames)]
    columns = header(next(ws.iter_rows(max_row=1)), course, entry.name)
    rows = _students(ws, columns, entry.name)
    papers, notes = _scan(folder, course, name, reader, digits)

    by_key: dict[str, list[Paper]] = {}
    for paper in papers:
        by_key.setdefault(paper.key, []).append(paper)
    unknown = sorted(set(by_key) - set(rows))
    if unknown:
        notes.append(f"not in the grade sheet, so left out: {', '.join(unknown)}.")
    missing = [k for k in rows if k not in by_key]
    if missing:
        notes.append(f"no photo for: {', '.join(missing)}.")

    lines = []
    for key in (k for k in rows if k in by_key):
        paper, issues = by_key[key][0], []
        read = paper.marks
        if any(p.marks != read for p in by_key[key][1:]):
            notes.append(f"{key}: two photos gave different marks, so none were entered.")
            issues.append("two photos gave different marks: type them")
            read = [None] * len(read)
        final = []
        for n, (item, value) in enumerate(zip(items, read, strict=False), 1):
            cell = ws.cell(rows[key], columns[item.id] + 1)
            if not blank(cell.value):
                typed = number(cell.value)
                typed = (away(cell.value) or str(cell.value).strip().lower()) if typed is None else typed
                if typed != value:
                    issues.append(f"Q{n}: kept the typed {_shown(typed)}, the photo says {_shown(value)}")
                final.append(typed)
            elif value is None:
                issues.append(f"Q{n} was not clear: type it")
                cell.fill = LOOK
                final.append(None)
            else:
                put(ws, cell.row, cell.column, value)
                final.append(value)
        issues += _total_issues(ws, rows[key], columns.get(total_heading(assessment)), final, read[-1])
        lines.append((not issues, key, read, issues, paper.picture))

    review = _review_sheet(wb)
    at = review.max_row + 1
    for row, (_, key, read, issues, picture) in enumerate(sorted(lines, key=lambda x: x[0]), at):
        shown = "   ".join([*(f"Q{n}: {_shown(v)}" for n, v in enumerate(read[:-1], 1)), f"Total: {_shown(read[-1])}"])
        for col, value in ((1, key), (2, assessment.name), (READ, shown), (ISSUE, "; ".join(issues)), (READER, reader.name)):
            put(review, row, col, value or None).alignment = Alignment(vertical="center", wrap_text=True)
        if issues:
            review.cell(row, ISSUE).fill = LOOK
        _, png = cv2.imencode(".png", cv2.resize(picture, None, fx=0.45, fy=0.45, interpolation=cv2.INTER_AREA))
        image = Picture(io.BytesIO(png.tobytes()))
        review.column_dimensions["C"].width = max(review.column_dimensions["C"].width, image.width / 7 + 2)
        review.row_dimensions[row].height = image.height * 0.75 + 6
        review.add_image(image, f"C{row}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "xb") as f:
        wb.save(f)
    unsure = sum(not fine for fine, *_ in lines)
    return [f"{len(lines)} papers were read; {unsure} need a closer look and are listed first.", *notes]


def _total_issues(ws, row: int, column: int | None, marks: list, written: Fraction | None) -> list[str]:
    """Compare with the grade sheet's total. Without one, the paper's own total is all there is."""
    known = number(ws.cell(row, column + 1).value) if column is not None else None
    if None in marks or EXCUSED in marks or any(isinstance(m, str) and m != ABSENT for m in marks):
        return []
    added = sum((m for m in marks if m != ABSENT), Fraction(0))
    if known is not None and added != known:
        return [f"the marks add up to {plain(added)}, the grade sheet says {plain(known)}"]
    if known is None:
        if written is None:
            return ["no total to check against"]
        if written != added:
            return [f"the marks add up to {plain(added)}, the paper says {plain(written)}"]
    return []
