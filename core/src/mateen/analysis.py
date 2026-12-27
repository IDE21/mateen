"""What the answers of the class say about each question. It points at questions to look at again, and decides nothing.

The limits were chosen by trials with invented classes: docs/superpowers/specs/2026-12-25-exams-design.md.
"""

from fractions import Fraction
from math import sqrt

from .marking import told

FEW = 10  # sheets: with fewer nothing is said
SURE = 40  # sheets: with fewer, too many sound questions seem to turn against the good students by chance
HARD, EASY = 0.3, 0.9
BETTER = 0.15  # how clearly those who chose another option did better, before the key is doubted


def _together(xs: list[float], ys: list[float]) -> float | None:
    """The correlation. None when one side is the same for all."""
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sx, sy = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
    if sx < 1e-12 or sy < 1e-12:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sqrt(sx * sy)


def analyse(papers: list[list[int]], key: list[int], marks: list[Fraction], options: int) -> dict:
    """papers: the option each student chose for each question, -1 for none."""
    size, enough = len(papers), len(papers) >= FEW
    out = {"papers": size, "enough": enough, "sure": size >= SURE, "average": "", "total": told(sum(marks, Fraction(0))), "questions": []}
    if not enough:
        return out
    totals = [sum((m for a, k, m in zip(p, key, marks, strict=True) if a == k), Fraction(0)) for p in papers]
    out["average"] = f"{float(sum(totals) / size):.1f}".removesuffix(".0")
    for q, (right, mark) in enumerate(zip(key, marks, strict=True)):
        chosen = [p[q] for p in papers]
        counts = [chosen.count(o) for o in range(options)]
        share, others = counts[right] / size, [float(t - (mark if c == right else 0)) for t, c in zip(totals, chosen, strict=True)]
        apart = _together([float(c == right) for c in chosen], others)
        most = max((o for o in range(options) if o != right), key=lambda o: counts[o])
        flags = []
        # those who chose the other option are the better students, and they are more
        if counts[most] > counts[right] and (_together([float(c == most) for c in chosen], others) or 0) > max(apart or 0, BETTER):
            flags.append("key")  # it explains the rest
        elif share < HARD:
            flags.append("hard")
        elif share > EASY:
            flags.append("easy")
        if not {"key", "easy"} & set(flags) and size >= SURE and apart is not None and apart < 0:
            flags.append("against")
        out["questions"].append({"n": q + 1, "right": right, "share": round(share * 100), "counts": counts, "empty": chosen.count(-1),
                                 "apart": round(apart, 2) if size >= SURE and apart is not None else None, "instead": most, "flags": flags})  # fmt: skip
    return out
