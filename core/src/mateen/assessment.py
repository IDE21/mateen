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
class Results:
    clos: tuple[CloResult, ...]
    distribution: dict[str, int]
    started: int
    completed: int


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
