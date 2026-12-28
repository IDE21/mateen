"""The question bank: the approved questions the instructor chose to keep for later exams. It stays on this computer.

It holds the work of years, so nothing here writes over what could not be read.
"""

import json
from collections.abc import Iterable
from datetime import date
from fractions import Fraction
from pathlib import Path

from .files import new_file, save_own

MOST = 5000
KINDS = {"choice", "true", "false", "essay", "problem"}
TEXTS = ("course", "kind", "question", "answer", "source", "place", "outcome")
LISTS = ("options", "points", "used")


def same(item: dict) -> tuple:
    """Two with the same are one question. Every sign counts: 2+3 is not 2-3, and "which is right?" is asked with many options."""
    return item["kind"], *(" ".join(t.split()) for t in (item["question"], *sorted(item["options"])))


def _whole(e: dict) -> dict:
    """An entry as it was kept. Raises when anything of it is not as it should be."""
    e = {name: e[name] for name in ("id", "right", "deep", "mark", *TEXTS, *LISTS)} | {"mark": Fraction(e["mark"])}
    texts = [*(e[name] for name in TEXTS), *(t for name in LISTS for t in e[name])]
    right = type(e["right"]) is int and 0 <= e["right"] < len(e["options"]) if e["kind"] == "choice" else e["right"] is None
    if type(e["id"]) is not int or not all(isinstance(t, str) for t in texts) or e["kind"] not in KINDS or not right or e["mark"] <= 0:
        raise ValueError
    return e


class Bank:
    def __init__(self, path: Path | None):
        self.path = path
        self.turn = 0  # goes up with every change, so that the page asks for the list only then
        self._entries: list[dict] = []
        self._closed = False
        if path and path.exists():
            self._read(path)

    def _read(self, path: Path) -> None:
        damaged = False
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(kept, list):
                raise ValueError
        except OSError:
            self._closed = True  # it may be whole: nothing is written over it
            return
        except ValueError:
            kept, damaged = [], True
        for e in kept:
            try:
                self._entries.append(_whole(e))
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                damaged = True
        if damaged:
            try:
                new_file(path.parent, f"{path.stem}-damaged", path.suffix).write_bytes(path.read_bytes())
            except OSError:
                self._closed = True

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> list[dict]:
        return [dict(e) for e in self._entries]

    def _keep(self, entries: list[dict]) -> None:
        """All of it or nothing. OSError: it could not be written."""
        if self._closed:
            raise PermissionError
        if self.path:
            text = json.dumps(entries, ensure_ascii=False, default=str)  # a mark becomes a text such as 3/2
            save_own(self.path, lambda path: path.write_text(text, encoding="utf-8"))
        self._entries = entries
        self.turn += 1

    def put(self, items: Iterable[dict], course: str, used: dict[tuple, date]) -> tuple[int, int]:
        """How many are new, and how many were there and have the new words now. used: when a question was printed, by what same gives."""
        entries = self.entries()
        at = {same(e): n for n, e in enumerate(entries) if e["course"] == course}
        following, added, changed = max((e["id"] for e in entries), default=0) + 1, 0, 0
        for item in items:
            name = same(item)
            days = [used[name].isoformat()] if name in used else []
            if name in at:
                old = entries[at[name]]
                new = old | item | {"used": sorted({*old["used"], *days})}
                changed += new != old
                entries[at[name]] = new
            else:
                at[name] = len(entries)
                entries.append({**item, "id": following, "course": course, "used": days})
                following, added = following + 1, added + 1
        if len(entries) > MOST:
            raise ValueError
        if added or changed:
            self._keep(entries)
        return added, changed

    def use(self, items: Iterable[dict], day: date) -> None:
        """These were printed."""
        names, said = {same(i) for i in items}, day.isoformat()
        now = [e | {"used": sorted({*e["used"], said})} if same(e) in names else e for e in self._entries]
        if now != self._entries:
            self._keep(now)

    def drop(self, ids: list[int]) -> None:
        self._keep([e for e in self._entries if e["id"] not in ids])
