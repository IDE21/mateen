"""Pure CLO attainment calculation. Exact fractions, no rounding."""

from dataclasses import dataclass
from fractions import Fraction

from .model import ABSENT, EXCUSED, NOT_CHOSEN, Clo, Course, Item, Student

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
class CloseCall:
    """What would change the verdict on an outcome."""

    student: bool  # one student more or fewer
    items: tuple[str, ...]  # questions of the outcome: without any one of them the verdict is another


@dataclass(frozen=True)
class Results:
    clos: tuple[CloResult, ...]
    distribution: dict[str, int]
    started: int
    completed: int
    excused: int = 0  # graded Incomplete for an excused item, but counted for the outcomes


def who_counted(results: Results) -> str:
    """The students behind the outcomes, in one place, so that every file says the same."""
    out = {s: results.distribution[s] for s in ("Withdrawn", "Denied", "In Progress", "Incomplete")}
    out["Incomplete"] -= results.excused
    left = ", ".join(f"{n} {s}" for s, n in out.items() if n)
    said = f"{results.started - sum(out.values())} of {results.started} students are counted for the outcomes."
    if left:
        said += f" Not counted: {left}."
    if n := results.excused:
        said += f" {n} student{'s' * (n > 1)} with an excused item {'are' if n > 1 else 'is'} graded Incomplete but still counted, on the other items only."
    return said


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


def student_weights(course: Course, student: Student, weights: dict[str, Fraction]) -> dict[str, Fraction]:
    """The weights for one student: the questions that were chosen share the whole weight of their paper."""
    if NOT_CHOSEN not in student.scores.values():
        return weights
    out = {}
    for a in course.assessments:
        items = [i for i in course.items if i.assessment == a.id]
        most = sum(i.max for i in items if student.scores[i.id] != NOT_CHOSEN)
        out |= {i.id: a.weight * i.max / most if most else Fraction(0) for i in items}
    return out


def marks(student: Student, items: list[Item], own: dict[str, Fraction]) -> tuple[Fraction, Fraction]:
    """Marks earned and marks available, leaving excused items and questions not chosen out of both."""
    earned = available = Fraction(0)
    for i in items:
        score = student.scores[i.id]
        if score in (EXCUSED, NOT_CHOSEN):
            continue
        available += own[i.id]
        if score != ABSENT:
            earned += score / i.max * own[i.id]
    return earned, available


def close_calls(course: Course, students: list[Student]) -> dict[str, CloseCall]:
    """The outcomes whose verdict hangs on one student, or on the link of one of their own questions.

    A question of another outcome that might belong here is not tried: that is true of most outcomes, so it would say nothing.
    """
    weights = {i.id: item_weight(course, i) for i in course.items}
    active = [(s, student_weights(course, s, weights)) for s in students if s.status == "active"]
    found = {}
    for clo in course.clos:
        if clo.target is None:
            continue
        items = [i for i in course.items if i.clo == clo.code]
        each = [{i.id: marks(s, [i], own) for i in items} for s, own in active]
        sums = [(sum(e for e, _ in one.values()), sum(a for _, a in one.values())) for one in each]

        def level(without: str | None = None) -> tuple[int, int]:
            left = [(e - one[without][0], a - one[without][1]) if without else (e, a) for (e, a), one in zip(sums, each, strict=True)]
            counted = [(e, a) for e, a in left if a]
            return sum(e >= course.threshold * a for e, a in counted), len(counted)

        achieved, counted = level()
        if not counted:
            continue
        met = achieved >= clo.target * counted
        student = (achieved + (-1 if met else 1) >= clo.target * counted) != met
        turns = tuple(i.id for i in items if (now := level(i.id))[1] and (now[0] >= clo.target * now[1]) != met)
        if student or turns:
            found[clo.code] = CloseCall(student, turns)
    return found


def evaluate(course: Course, students: list[Student]) -> Results:
    weights = {i.id: item_weight(course, i) for i in course.items}
    active = [s for s in students if s.status == "active"]
    shares = {id(s): student_weights(course, s, weights) for s in active}

    clos = []
    for clo in course.clos:
        items = [i for i in course.items if i.clo == clo.code]
        counted = [(e, a) for e, a in (marks(s, items, shares[id(s)]) for s in active) if a]
        achieved = sum(e >= course.threshold * a for e, a in counted)
        actual = Fraction(achieved, len(counted)) if counted else None
        met = None if actual is None or clo.target is None else actual >= clo.target
        weight = sum(weights[i.id] for i in items)
        clos.append(CloResult(clo, weight, achieved, len(counted), actual, met))

    distribution = dict.fromkeys(DISTRIBUTION, 0)
    completed = excused = 0
    for s in students:
        if s.status != "active":
            distribution[s.status.title()] += 1
        elif EXCUSED in s.scores.values():
            distribution["Incomplete"] += 1
            excused += 1
        else:
            total = marks(s, list(course.items), shares[id(s)])[0]
            grade = next(g for g, low in GRADES if total >= low)
            distribution[grade] += 1
            distribution["Fail" if grade == "F" else "Pass"] += 1
            completed += 1
    return Results(tuple(clos), distribution, len(students), completed, excused)
