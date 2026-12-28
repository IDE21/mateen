"""Excel as a Word document in memory, and the tables of a document as an Excel workbook.

Each reader keeps one way to look at a file, and every kind of file that an instructor has fits it.
"""

import datetime
import re
from collections.abc import Callable
from pathlib import Path

from docx import Document
from openpyxl import Workbook

from .files import open_book

BOOKS = {".xlsx", ".xlsm"}
MOST_ROWS, MOST_COLUMNS = 5000, 60  # of one sheet. A sheet can claim a million empty rows
UNNAMED = re.compile(r"(?:sheet|ورقة|worksheet|table)\s*\d*", re.IGNORECASE)  # the names that Excel gives


def _shown(cell) -> str:
    """The value as Excel shows it: 0.3 in a percentage cell is 30%, and an outcome 1.10 is not 1.1."""
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat() if value.time() == datetime.time() else value.isoformat(" ")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value).strip()
    how = re.fullmatch(r"[#,]*0(?:\.(0+))?(%)?", cell.number_format or "")
    if how and (how[1] or how[2]):
        scaled = value * 100 if how[2] else value
        text = f"{scaled:.{len(how[1] or '')}f}"
        if abs(float(text) - scaled) < 1e-9:  # never a rounded figure
            return text + (how[2] or "")
        return f"{scaled:.15g}{how[2] or ''}"
    return f"{value:.15g}" if isinstance(value, float) else str(value)


def _rows(ws) -> list[tuple[int, list[str]]]:
    """Every row with its number. A merged cell says its text in each of its places."""
    rows = {}
    for cells in ws.iter_rows(max_row=min(ws.max_row or 1, MOST_ROWS), max_col=min(ws.max_column or 1, MOST_COLUMNS)):
        rows[cells[0].row] = [_shown(c) for c in cells]
    for area in ws.merged_cells.ranges:
        text = rows.get(area.min_row, [""] * area.min_col)[area.min_col - 1] if area.min_col <= MOST_COLUMNS else ""
        for r in range(area.min_row, min(area.max_row, MOST_ROWS) + 1):
            for c in range(area.min_col, min(area.max_col, MOST_COLUMNS) + 1):
                if text and r in rows and c <= len(rows[r]):
                    rows[r][c - 1] = text
    return sorted(rows.items())


def book_as_document(path: Path, begins: Callable[[list[str]], bool]):
    """begins: whether a row holds the headings of a table, which then starts there also without an empty row before it."""
    book = open_book(path, data_only=True)
    doc = Document()

    def line(text: str, ws, row: int, style: str | None = None) -> None:
        p = doc.add_paragraph(text, style=style)
        p._p.set("sheet", ws.title)
        p._p.set("row", str(row))

    def write(block: list[tuple[int, list[str]]], ws) -> None:
        while block and sum(map(bool, block[0][1])) == 1:  # lines above the table, or a sheet of lines
            row, cells = block.pop(0)
            line(next(filter(None, cells)), ws, row)
        if not block:
            return
        used = [c for c in range(len(block[0][1])) if any(cells[c] for _, cells in block)]
        table = doc.add_table(rows=len(block), cols=len(used))
        table._tbl.set("sheet", ws.title)
        table._tbl.set("row", str(block[0][0]))
        for tr, (row, cells) in zip(table._tbl.tr_lst, block, strict=True):
            tr.set("sheet", ws.title)
            tr.set("row", str(row))
            for tc, c in zip(tr.tc_lst, used, strict=True):
                if cells[c]:
                    tc.p_lst[0].add_r().text = cells[c]
        doc.add_paragraph()  # two tables that touch would be one in Word

    for ws in book.worksheets:
        if ws.sheet_state != "visible":  # the instructor does not see it
            continue
        rows = _rows(ws)
        if not any(any(cells) for _, cells in rows):
            continue
        if not UNNAMED.fullmatch(ws.title.strip()):
            line(ws.title, ws, 1, "Heading 1")
        block: list[tuple[int, list[str]]] = []
        for row, cells in rows:
            if not any(cells) or (block and begins(cells)):
                write(block, ws)
                block = []
            if any(cells):
                block.append((row, cells))
        write(block, ws)
    return doc


def _value(text: str) -> str | int | float | None:
    """Marks become numbers. A long number is a student's, and stays as it is written."""
    text = " ".join(text.split())
    plain = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789."))
    if re.fullmatch(r"(?:0|[1-9]\d{0,2})", plain):
        return int(plain)
    return float(plain) if re.fullmatch(r"\d{1,3}\.\d+", plain) else text or None


def tables_as_book(tables: list[list[list[str]]]) -> Workbook:
    """Each table on a sheet. One that goes on, with its headings said again or not, goes on in the same sheet."""
    book = Workbook()
    book.remove(book.active)
    ws, heads = None, None
    for rows in tables:
        if not rows:
            continue
        again = heads is not None and rows[0] == heads
        if again or (ws is not None and len(rows[0]) == len(heads) and re.search(r"\d{4,}", " ".join(rows[0]))):
            rows = rows[again:]
        else:
            ws, heads = book.create_sheet(), rows[0]
        for row in rows:
            ws.append([_value(c) for c in row])
    return book
