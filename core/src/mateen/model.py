"""Plain data types shared by every part of the engine."""

from dataclasses import dataclass, field
import datetime
from fractions import Fraction

DOMAINS = ("knowledge", "skills", "values")
STATUSES = ("active", "withdrawn", "denied", "in progress", "incomplete")
ABSENT = "absent"
EXCUSED = "excused"
NOT_CHOSEN = "not chosen"  # a question left out of a paper that lets the student choose


@dataclass(frozen=True)
class Assessment:
    id: str
    name: str
    weight: Fraction
    counts: Fraction | None = None  # the marks that count, when the student chooses some of the questions


@dataclass(frozen=True)
class Clo:
    code: str
    domain: str
    text: str
    plo: str
    target: Fraction | None
    standard: str | None = None


@dataclass(frozen=True)
class Item:
    id: str
    assessment: str
    max: Fraction
    clo: str


@dataclass(frozen=True)
class PreviousAction:
    """An improvement promised last time, and how much of it was done."""

    action: str
    achieved: Fraction
    comment: str | None = None


@dataclass(frozen=True)
class LastResult:
    """An outcome in the report of the last offering. Shares as they were printed there."""

    code: str
    text: str
    target: Fraction | None = None
    actual: Fraction | None = None
    threshold: Fraction | None = None  # of the marks, to achieve it


@dataclass(frozen=True)
class Topic:
    """A topic of the specification. covered None: the instructor did not say."""

    topic: str
    covered: bool | None = None
    reason: str | None = None
    impact: str | None = None
    instead: str | None = None


@dataclass(frozen=True)
class ReportFacts:
    """What only the instructor knows. Anything missing is left for them in the report."""

    location: str | None = None
    sections: int | None = None
    date: datetime.date | None = None  # not "date | None": before Python 3.14 the field hides the type
    first_offering: bool = False
    student_evaluation: str | None = None
    previous_actions: tuple[PreviousAction, ...] = ()
    last_results: tuple[LastResult, ...] = ()
    topics: tuple[Topic, ...] = ()


@dataclass(frozen=True)
class Course:
    code: str
    title: str
    program: str
    department: str
    college: str
    institution: str
    academic_year: str
    semester: str
    instructor: str
    coordinator: str
    section: str
    threshold: Fraction
    threshold_source: str
    assessments: tuple[Assessment, ...]
    clos: tuple[Clo, ...]
    items: tuple[Item, ...]
    report: ReportFacts = ReportFacts()


@dataclass(frozen=True)
class Student:
    key: str
    status: str
    row: int
    scores: dict[str, Fraction | str]
    section: str = ""  # only when several sections stand in one report


@dataclass(frozen=True)
class Row:
    """Wording for one place in the report."""

    place: str
    text: str
    actions: str = ""
    support: str = ""
    question: str = field(default="", compare=False)
    results: str = field(default="", compare=False)


class InputError(Exception):
    """Every problem found in the input files, reported together."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems
