"""Plain data types shared by every part of the engine."""

from dataclasses import dataclass, field
from fractions import Fraction

DOMAINS = ("knowledge", "skills", "values")
STATUSES = ("active", "withdrawn", "denied", "incomplete")
ABSENT = "absent"
EXCUSED = "excused"


@dataclass(frozen=True)
class Assessment:
    id: str
    name: str
    weight: Fraction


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


@dataclass(frozen=True)
class Student:
    key: str
    status: str
    row: int
    scores: dict[str, Fraction | str]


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
