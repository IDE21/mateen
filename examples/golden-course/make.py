"""Find marks that fit design.py, then write grades.xlsx, course.toml and answers.json. No real student.

Run from core/: uv run python ../examples/golden-course/make.py
"""

import json
import random
from pathlib import Path

from design import ACHIEVED, ASSESSMENTS, CLOS, COURSE, GRADES, ITEMS, REPORT, SHOWN, STATUS, THRESHOLD, THRESHOLD_SOURCE, TRAPS
from documents import TOPICS
from openpyxl import Workbook

HERE = Path(__file__).parent
LOW = {"A+": 95, "A": 90, "B+": 85, "B": 80, "C+": 75, "C": 70, "D+": 65, "D": 60, "F": 40}
HIGH = {"A+": 101, "A": 95, "B+": 90, "B": 85, "C+": 80, "C": 75, "D+": 70, "D": 65, "F": 60}
# Outcomes missed by a student with this grade. The column sums must reach the counts in design.py.
MISSES = {"A+": (0,), "A": (0, 1), "B+": (1,), "B": (1, 2), "C+": (2,), "C": (2, 3), "D+": (3,), "D": (3, 4), "F": (4, 5), None: (0, 1, 2)}
# Whole thousandths of a course mark, so no rounding can creep in: one raw mark of each item.
UNIT = {i: carries * 1000 * 1000 // top for i, (_, top, _, carries, _) in ITEMS.items()}
OF = {c: [i for i, item in ITEMS.items() if item[2] == c] for c in CLOS}


def level(marks: dict, clo: str) -> bool | None:
    """Did this student earn at least 80% of the course marks available for the outcome?"""
    got = room = 0
    for i in OF[clo]:
        if marks[i] == "excused":
            continue
        room += ITEMS[i][3] * 10**6
        got += 0 if marks[i] == "absent" else round(marks[i] * 10) * UNIT[i] // 10
    return None if not room else got * 10 >= room * 8 - 10  # 10 = a hundred-thousandth of a mark


def total(marks: dict) -> float:
    return sum(m * ITEMS[i][3] / ITEMS[i][1] for i, m in marks.items() if not isinstance(m, str))


def plan(rng) -> list[tuple[dict, set]] | None:
    """Give every active student a grade and the outcomes they miss."""
    people = [dict(t) for t in TRAPS]
    for grade, n in GRADES.items():
        people += [{"grade": grade}] * (n - sum(t["grade"] == grade for t in TRAPS))
    left = {c: counted - won for c, (won, counted) in ACHIEVED.items()}
    out = []
    for p in people:
        missed = {p["lost"]} if "lost" in p else set()
        out.append((p, missed, rng.choice([n for n in MISSES[p["grade"]] if n >= len(missed)])))
        for c in missed:
            left[c] -= 1
    for clo in sorted(left, key=left.get, reverse=True):
        free = [
            (p, m) for p, m, n in out
            if len(m) < n and clo not in m and p.get("won") != clo and p.get("marks", {}).get(OF[clo][0]) != "excused"
            and not (p["grade"] == "A" and clo in ("2.1", "2.2"))  # too heavy to miss with an A
        ]  # fmt: skip
        if left[clo] < 0 or len(free) < left[clo]:
            return None
        for _, m in rng.sample(free, left[clo]):
            m.add(clo)
    return [(p, m) for p, m, _ in out]


def fill(rng, person: dict, missed: set) -> dict | None:
    """Half marks that give this student exactly the planned outcomes and grade."""
    grade = person["grade"]
    for _ in range(60000):
        marks = {}
        strong, weak = rng.uniform(0.82, 1), rng.uniform(0.25, 0.8)
        for i, (_, top, clo, _, _) in ITEMS.items():
            aim = weak if clo in missed else strong
            marks[i] = min(top, max(0, round(top * rng.gauss(aim, 0.06) * 2) / 2))
        marks |= person.get("marks", {})
        t = total(marks)
        if grade and not LOW[grade] <= t < HIGH[grade]:
            continue
        if "total" in person and t != person["total"]:
            continue
        if all(level(marks, c) in (None, c not in missed) for c in CLOS):
            return marks
    return None


def students(rng) -> list[dict]:
    while True:
        planned = plan(rng)
        if not planned:
            continue
        rows = []
        for person, missed in planned:
            marks = fill(rng, person, missed)
            if marks is None:
                break
            rows.append({"status": "active", "marks": marks, "why": person.get("why")})
        else:
            break
    # Students who left keep some high marks: counting them would change every outcome.
    for status, n in STATUS.items():
        for k in range(n):
            marks = {i: item[1] for i, item in ITEMS.items() if k == 0 or item[0] in ("quizzes", "midterm")}
            rows.append({"status": status, "marks": marks if k < 2 else {}, "why": f"{status}: not counted for outcomes"})
    rng.shuffle(rows)
    return [{"key": f"G{n:03}", **r} for n, r in enumerate(rows, 1)]


def quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def course_toml() -> str:
    lines = ["# Synthetic course with known answers. See README.md.", "", "[course]"]
    lines += [f"{k} = {quoted(v)}" for k, v in COURSE.items()]
    lines += ["", "[policy]", f"mastery_threshold = {THRESHOLD}", f"source = {quoted(THRESHOLD_SOURCE)}"]
    lines += ["", "[report]", f"location = {quoted(REPORT['location'])}", f"sections = {REPORT['sections']}", f"date = {REPORT['date']}",
              "first_offering = true", 'student_evaluation = "No survey: this course is synthetic."']  # fmt: skip
    for key, (name, weight, _) in ASSESSMENTS.items():
        lines += ["", "[[assessments]]", f"id = {quoted(key)}", f"name = {quoted(name)}", f"weight = {weight}"]
    for code, (domain, text, plo, target) in CLOS.items():
        lines += ["", "[[clos]]", f"code = {quoted(code)}", f"domain = {quoted(domain)}", f"text = {quoted(text)}",
                  f"plo = {quoted(plo)}", f"target = 0.{target}"]  # fmt: skip
    for key, (assessment, top, clo, _, _) in ITEMS.items():
        lines += ["", "[[items]]", f"id = {quoted(key)}", f"assessment = {quoted(assessment)}", f"max = {top}", f"clo = {quoted(clo)}"]
    for topic, _ in TOPICS:
        lines += ["", "[[topics]]", f"topic = {quoted(topic)}", "covered = true"]
    return "\n".join(lines) + "\n"


def main() -> None:
    rows = students(random.Random(1448))
    wb = Workbook()
    ws = wb.active
    ws.title = "Grades"
    heads = ["student_key", "status"]
    for a in ASSESSMENTS:
        heads += [i for i, item in ITEMS.items() if item[0] == a] + [f"{a} total"]
    ws.append(heads)
    for r in rows:
        line = [r["key"], r["status"]]
        for a in ASSESSMENTS:
            marks = [r["marks"].get(i) for i, item in ITEMS.items() if item[0] == a]
            full = r["status"] == "active" and "excused" not in marks
            line += [*marks, sum(m for m in marks if m != "absent") if full else None]
        ws.append(line)
    wb.save(HERE / "grades.xlsx")
    (HERE / "course.toml").write_text(course_toml(), encoding="utf-8")
    answers = {
        "note": "Synthetic. Decided in design.py and recomputed by verify.py, neither of which uses Mateen.",
        "shown": SHOWN,
        "achieved": {c: {"achieved": a, "counted": n} for c, (a, n) in ACHIEVED.items()},
        "item_weight": {i: item[3] for i, item in ITEMS.items()},
        "item_clo": {i: item[2] for i, item in ITEMS.items()},
        "students": {
            r["key"]: {c: level(r["marks"], c) for c in CLOS} for r in rows if r["status"] == "active"
        },
        "traps": {r["key"]: r["why"] for r in rows if r["why"]},
    }  # fmt: skip
    (HERE / "answers.json").write_text(json.dumps(answers, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
