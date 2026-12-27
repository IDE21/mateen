"""Two versions of one exam, so that neighbours do not have the same paper.

The second has the same questions in another order, and their options too. A sheet says of which exam and version it is,
and its answers are turned into the order of the first one: marks, file and grades know that order only.
"""

import json
import random
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .bubbles import CODES
from .files import save_own

MOST = 50  # exams whose keys are kept
TRIES = 400


@dataclass(frozen=True)
class Version:
    code: int  # of the exam
    options: int
    key: list[int]  # of the first version, as everything here that does not say otherwise
    marks: list[Fraction]
    order: list[int]  # which question is at each place of the second
    turned: list[list[int]]  # and at each place, which option each of its options is

    def to_first(self, answers: list[int | None]) -> list[int | None]:
        found: list[int | None] = [None] * len(answers)
        for question, options, a in zip(self.order, self.turned, answers, strict=True):
            found[question] = a if a is None or a < 0 else options[a]
        return found

    def to_second(self, answers: list[int | None]) -> list[int | None]:
        return [a if (a := answers[question]) is None or a < 0 else options.index(a) for question, options in zip(self.order, self.turned, strict=True)]


def second(key: list[int], parts: list[str], fixed: list[bool], options: int, chance: random.Random) -> tuple[list[int], list[list[int]]]:
    """Another order: each part by itself, and as few places as can be with the same question or the same right letter. fixed: its options stay."""
    best = None
    for _ in range(TRIES):
        order = []
        for part in dict.fromkeys(parts):
            mine = [n for n, p in enumerate(parts) if p == part]
            order += chance.sample(mine, len(mine))
        turned = []
        for place, n in enumerate(order):
            now = list(range(options))
            if parts[n] == "choice" and not fixed[n]:
                chance.shuffle(now)
                while now.index(key[n]) == key[place]:
                    chance.shuffle(now)
            turned.append(now)
        same = sum(n == p for p, n in enumerate(order))
        alike = sum(turned[p].index(key[n]) == key[p] for p, n in enumerate(order))
        if best is None or (same, alike) < best[0]:
            best = (same, alike), order, turned
    return best[1], best[2]


class Versions:
    """The keys, by the code on the sheets. They outlive the exam on the page: its sheets may come after the next one was begun."""

    def __init__(self, path: Path | None):
        self.path = path
        self._here: list[dict] = []  # without a place for the settings

    def _all(self) -> list[dict]:
        if not self.path:
            return self._here
        try:
            kept = json.loads(self.path.read_text(encoding="utf-8"))
            return kept if isinstance(kept, list) else []
        except (OSError, ValueError):
            return []

    def get(self, code: int) -> Version | None:
        try:
            v = next(v for v in self._all() if v["code"] == code)
            made = Version(v["code"], v["options"], v["key"], [Fraction(m) for m in v["marks"]], v["order"], v["turned"])
            size = len(made.key)
            right = len(made.marks) == size and sorted(made.order) == list(range(size)) and len(made.turned) == size and all(sorted(t) == list(range(made.options)) for t in made.turned)
            return made if right and all(0 <= k < made.options for k in made.key) else None
        except (StopIteration, KeyError, TypeError, ValueError, ZeroDivisionError):
            return None

    def add(self, options: int, key: list[int], marks: list[Fraction], order: list[int], turned: list[list[int]]) -> Version:
        """OSError: it could not be kept, and the sheets could not be marked."""
        kept = self._all()
        used = {v.get("code") for v in kept if isinstance(v, dict)}
        code = random.SystemRandom().choice([n for n in range(1, CODES) if n not in used])
        new = {"code": code, "options": options, "key": key, "marks": [str(m) for m in marks], "order": order, "turned": turned}
        kept = [*kept, new][-MOST:]
        if self.path:
            text = json.dumps(kept)
            save_own(self.path, lambda path: path.write_text(text, encoding="utf-8"))
        else:
            self._here = kept
        return Version(code, options, key, marks, order, turned)
