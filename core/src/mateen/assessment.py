"""Pure CLO attainment calculation. Exact fractions, no rounding."""

from dataclasses import dataclass
from fractions import Fraction

from .model import ABSENT, EXCUSED, Clo, Course, Item, Student

GRADES = (
    ("A+", 95), ("A", 90), ("B+", 85), ("B", 80), ("C+", 75),
    ("C", 70), ("D+", 65), ("D", 60), ("F", 0),
)  # fmt: skip
DISTRIBUTION = (*(g for g, _ in GRADES), "Denied", "In Progress", "Incomplete", "Pass", "Fail", "Withdrawn")


@dataclass(frozen=True)
class CloResult:
    clo: Clo
    weight: Fraction
    achieved: int
    counted: int
    actual: Fraction | None
    met_target: bool | None


@dataclass(frozen=True)
class Change:
    """An outcome now and in the last offering, both as printed. why: the reason the two cannot be compared."""

    code: str
    before: Fraction | None
    now: Fraction | None
    why: str = ""
    points: Fraction | None = None
    again: bool = False  # below its target both times


@dataclass(frozen=True)
class Results:
    clos: tuple[CloResult, ...]
    distribution: dict[str, int]
    started: int
    completed: int


def compare(course: Course, results: Results) -> list[Change]:
    """Only like with like: the same outcome in the same words, achieved by the same rule."""
    last = {r.code: r for r in course.report.last_results}
    found = []
    for r in results.clos if last else ():
        old = last.get(r.clo.code)
        before = old and old.actual
        now = None if r.actual is None else Fraction(int(r.actual * 1000 + Fraction(1, 2)), 1000)
        if old is None:
            why = "new"
        elif " ".join(old.text.casefold().split()) != " ".join(r.clo.text.casefold().split()):
            why = "text"
        elif before is None or now is None:
            why = "unmeasured"
        elif old.threshold != course.threshold:
            why = "threshold"
        else:
            missed = old.target is not None and before < old.target and r.met_target is False
            found.append(Change(r.clo.code, before, now, "", now - before, missed))
            continue
        found.append(Change(r.clo.code, before, now, why))
    return found


def item_weight(course: Course, item: Item) -> Fraction:
    """Course marks carried by one item: its share of its assessment's weight."""
    weight = next(a.weight for a in course.assessments if a.id == item.assessment)
    return weight * item.max / sum(i.max for i in course.items if i.assessment == item.assessment)


def evaluate(course: Course, students: list[Student]) -> Results:
    weights = {i.id: item_weight(course, i) for i in course.items}
    active = [s for s in students if s.status == "active"]

    def marks(student: Student, items: list[Item]) -> tuple[Fraction, Fraction]:
        """Marks earned and marks available, leaving excused items out of both."""
        earned = available = Fraction(0)
        for i in items:
            score = student.scores[i.id]
            if score == EXCUSED:
                continue
            available += weights[i.id]
            if score != ABSENT:
                earned += score / i.max * weights[i.id]
        return earned, available

    clos = []
    for clo in course.clos:
        items = [i for i in course.items if i.clo == clo.code]
        counted = [(e, a) for e, a in (marks(s, items) for s in active) if a]
        achieved = sum(e >= course.threshold * a for e, a in counted)
        actual = Fraction(achieved, len(counted)) if counted else None
        met = None if actual is None or clo.target is None else actual >= clo.target
        weight = sum(weights[i.id] for i in items)
        clos.append(CloResult(clo, weight, achieved, len(counted), actual, met))

    distribution = dict.fromkeys(DISTRIBUTION, 0)
    completed = 0
    for s in students:
        if s.status != "active":
            distribution[s.status.title()] += 1
        elif EXCUSED in s.scores.values():
            distribution["Incomplete"] += 1
        else:
            total = marks(s, list(course.items))[0]
            grade = next(g for g, low in GRADES if total >= low)
            distribution[grade] += 1
            distribution["Fail" if grade == "F" else "Pass"] += 1
            completed += 1
    return Results(tuple(clos), distribution, len(students), completed)
