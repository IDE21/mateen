"""What stands in a grade file, told before any figure is worked out, so that a wrong file or column is seen early."""

from fractions import Fraction
from pathlib import Path

from .inputs import full_marks, load_grades, plain
from .model import ABSENT, EXCUSED, NOT_CHOSEN, Course, InputError

SHOWN = 5  # problems told at once


def look(path: Path, course: Course) -> dict:
    found = {"file": path.name, "students": 0, "active": 0, "away": {}, "marks": 0, "absent": 0, "excused": 0, "unchosen": 0, "averages": [],
             "empty": 0, "problems": [], "more": 0, "notes": []}  # fmt: skip
    try:
        students, notes = load_grades(path, course)
    except InputError as e:
        rest = [p for p in e.problems if ": empty. Enter a score" not in p]
        return found | {"empty": len(e.problems) - len(rest), "problems": rest[:SHOWN], "more": max(0, len(rest) - SHOWN)}
    active = [s for s in students if s.status == "active"]
    cells = [v for s in active for v in s.scores.values()]
    said = {w: cells.count(w) for w in (ABSENT, EXCUSED, NOT_CHOSEN)}
    statuses = [s.status for s in students if s.status != "active"]
    averages = []
    for a in course.assessments:
        items = [i.id for i in course.items if i.assessment == a.id]
        sat = [marks for s in active if not {ABSENT, EXCUSED} & set(marks := [s.scores[i] for i in items])]
        if sat:
            mean = Fraction(sum(m for marks in sat for m in marks if m != NOT_CHOSEN)) / len(sat)
            averages.append([a.name, f"{round(float(mean), 1):g}", plain(full_marks(course, a))])
    return found | {
        "students": len(students), "active": len(active), "away": {s: statuses.count(s) for s in dict.fromkeys(statuses)},
        "marks": len(cells) - sum(said.values()), "absent": said[ABSENT], "excused": said[EXCUSED], "unchosen": said[NOT_CHOSEN],
        "averages": averages, "notes": notes,
    }  # fmt: skip
