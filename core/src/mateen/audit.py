"""Write the audit file: where every reported number came from. No student keys."""

import hashlib
import json
from importlib.metadata import version
from pathlib import Path

from .assessment import Results, evaluate, who_counted
from .drafts import Drafts
from .inputs import item_columns, photo_papers
from .model import Course, Student
from .report import BANNER

RULE = (
    "actual = achieved / counted. A student achieves the outcome when marks earned are at least "
    "mastery_threshold x marks available. absent = 0; excused items and "
    "questions that the student did not choose are left out. A student whose status is withdrawn, denied, in progress or "
    "incomplete is not counted. An active student with an excused item is counted, on the other items."
)


def _source(path: Path) -> dict:
    return {"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def write_audit(
    path: Path,
    course: Course,
    results: Results,
    inputs: list[Path],
    students: list[Student],
    drafts: tuple[Path, Drafts] | None = None,
    form: tuple[Path, list[str]] | None = None,
) -> None:
    """inputs is [course file, grade file of each section]; drafts is the reviewed file and what was accepted from it; form is the empty form and what was left in it."""
    parts = []  # each grade file: its section, its students, and where its columns stand
    for grades, name in zip(inputs[1:], dict.fromkeys(s.section for s in students), strict=True):
        own = [s for s in students if s.section == name]
        parts.append((name, grades, own, *item_columns(grades)))

    def ranges(items: list[str]) -> list[str]:
        return [
            f"{f'section {name}: ' if name else ''}{sheet}!{columns[i]}{own[0].row}:{columns[i]}{own[-1].row}"
            for name, _, own, sheet, columns in parts for i in items
        ]  # fmt: skip

    clos = []
    for r in results.clos:
        items = [i.id for i in course.items if i.clo == r.clo.code]
        clos.append(
            {
                "code": r.clo.code,
                "standard": r.clo.standard,
                "achieved": r.achieved,
                "counted": r.counted,
                "actual": None if r.actual is None else float(r.actual),
                "target": None if r.clo.target is None else float(r.clo.target),
                "met_target": r.met_target,
                "items": items,
                "source_ranges": ranges(items),
            }
        )
    data = {
        "notice": BANNER,
        "mateen_version": version("mateen"),
        "inputs": [_source(p) for p in inputs],
        "drafts": drafts
        and {
            **_source(drafts[0]),
            "model": drafts[1].model,
            "accepted": [r.place for r in drafts[1].rows],
        },
        "form": form and {**_source(form[0]), "left": form[1]},
        "marks_from_photos": [p | ({"section": name} if name else {}) for name, grades, *_ in parts for p in photo_papers(grades)],
        **({"sections": [
            {"section": name, "file": grades.name, "students_started": len(own), "students_completed": evaluate(course, own).completed}
            for name, grades, own, *_ in parts
        ]} if len(parts) > 1 else {}),
        "policy": {
            "mastery_threshold": float(course.threshold),
            "source": course.threshold_source,
        },
        "rule": RULE,
        "students_counted": who_counted(results),
        "clos": clos,
        "last_offering": [
            {
                "code": r.code,
                "actual": None if r.actual is None else float(r.actual),
                "target": None if r.target is None else float(r.target),
                "mastery_threshold": None if r.threshold is None else float(r.threshold),
            }
            for r in course.report.last_results
        ],
        "distribution": results.distribution,
        "students_started": results.started,
        "students_completed": results.completed,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
