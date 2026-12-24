"""Write the audit file: where every reported number came from. No student keys."""

import hashlib
import json
from importlib.metadata import version
from pathlib import Path

from .assessment import Results
from .inputs import SHEET, item_columns
from .model import Course, Student

RULE = (
    "actual = achieved / counted. A student achieves the outcome when marks earned are at least "
    "mastery_threshold x marks available. absent = 0; excused items are left out; "
    "withdrawn, denied and incomplete students are not counted."
)


def write_audit(
    path: Path, course: Course, results: Results, inputs: list[Path], students: list[Student]
) -> None:
    """inputs is [course file, grade file]."""
    columns = item_columns(inputs[1])
    first, last = students[0].row, students[-1].row
    clos = []
    for r in results.clos:
        items = [i.id for i in course.items if i.clo == r.clo.code]
        clos.append(
            {
                "code": r.clo.code,
                "achieved": r.achieved,
                "counted": r.counted,
                "actual": None if r.actual is None else float(r.actual),
                "target": None if r.clo.target is None else float(r.clo.target),
                "met_target": r.met_target,
                "items": items,
                "source_ranges": [f"{SHEET}!{columns[i]}{first}:{columns[i]}{last}" for i in items],
            }
        )
    data = {
        "mateen_version": version("mateen"),
        "inputs": [
            {"name": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in inputs
        ],
        "policy": {
            "mastery_threshold": float(course.threshold),
            "source": course.threshold_source,
        },
        "rule": RULE,
        "clos": clos,
        "distribution": results.distribution,
        "students_started": results.started,
        "students_completed": results.completed,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
