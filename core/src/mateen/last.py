"""Read the report of the last offering: what it promised, and how much of each outcome was achieved.

Tables are found by their headings, so a report the instructor finished in Word still works.
"""

import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .intake import LATIN, _open, _rows
from .model import InputError, LastResult
from .report import TODO
from .review import CONTROL

LONGEST = 2000  # characters of one action
MOST = 60  # actions, and outcomes


@dataclass(frozen=True)
class Last:
    code: str
    title: str
    year: str
    semester: str
    plan: tuple[str, ...]
    results: tuple[LastResult, ...]


def _share(text: str) -> Fraction | None:
    """75.0%, or 75.0% (24 of 32), as a part of 1. Anything else, such as N/A, is not a figure."""
    found = re.fullmatch(r"(\d{1,3}(?:\.\d{1,3})?)\s*%(?:\s*\(\d+ of \d+\))?", text.translate(LATIN).strip())
    value = Fraction(found[1]) / 100 if found else None
    return value if value is not None and value <= 1 else None


def _line(text: str) -> str:
    return " ".join(CONTROL.sub(" ", text).split())


def _under(tables: list[list[list[str]]], *heads: str) -> list[list[str]]:
    """The rows of the first table with these headings, with only their columns."""
    for rows in tables:
        for n, row in enumerate(rows[:3]):
            names = [_line(c).lower() for c in row]
            at = [next((i for i, name in enumerate(names) if name.startswith(h)), None) for h in heads]
            if None not in at:
                return [[r[i] for i in at] for r in rows[n + 1 :] if len(r) > max(at)]
    return []


def read_last(path: Path) -> Last:
    path = Path(path)
    doc = _open(path)
    tables = [_rows(t._tbl) for t in doc.tables]
    about = {_line(r[0]).lower(): _line(r[1]) for rows in tables[:3] for r in rows if len(r) == 2}
    least = re.search(r"earned at least ([\d.]+\s*%) of the marks", " ".join(p.text for p in doc.paragraphs))
    threshold = _share(least[1]) if least else None

    results: dict[str, LastResult] = {}
    for code, text, target, actual in _under(tables, "code", "clo", "targeted level", "actual level"):
        code, text = _line(code), _line(text.split("\nStandard: ")[0])
        if code and text and code != text and code not in results:  # a merged row holds the name of a domain
            results[code] = LastResult(code, text, _share(target), _share(actual), threshold)
    plan = []
    for wish, steps in _under(tables, "recommendation", "action"):
        parts = [p for p in (_line(wish), _line(steps)) if p and p != TODO]
        said = " ".join(p if p[-1] in ".!?؟" or p is parts[-1] else f"{p}." for p in parts)[:LONGEST]
        if said and said not in plan:
            plan.append(said)
    if not results and not plan:
        raise InputError([f"{path.name}: this is not a course report with outcomes or an improvement plan."])
    known = [about.get(name, "") for name in ("course code", "course title", "academic year", "semester")]
    return Last(*known, tuple(plan[:MOST]), tuple(results.values())[:MOST])
