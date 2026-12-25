"""Write each course's files: specification, papers, class list, marks, the finished report and answers.json.

The answers are exact fractions, straight from the rules in ../golden-course/README.md. Nothing here imports mateen.
Run from core/: uv run python ../examples/synthetic-courses/make.py [COURSE ...]
"""

import json
import random
import sys
from fractions import Fraction as F
from pathlib import Path

from courses import COURSES
from docx import Document
from docx.shared import RGBColor
from openpyxl import Workbook

HERE = Path(__file__).parent
SCALE = [(95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (75, "C+"), (70, "C"), (65, "D+"), (60, "D"), (0, "F")]


def new(c):
    doc = Document()
    run = doc.sections[0].header.paragraphs[0].add_run(c["words"]["mark"])
    run.bold, run.font.color.rgb = True, RGBColor(0xB0, 0x20, 0x20)
    return doc


def table(doc, rows):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = "Table Grid"
    for row in rows:
        for cell, value in zip(t.add_row().cells, row, strict=True):
            cell.text = str(value)
    doc.add_paragraph()


def specification(c, path):
    doc, w = new(c), c["words"]
    table(doc, list(zip(w["facts"], c["facts"])))
    rows = [w["clos"]]
    for n, (domain, title) in enumerate(w["domains"].items(), 1):
        rows += [(f"{n}.0", title, "", "", ""), *((k, v[1], v[2], "-", v[4]) for k, v in c["clos"].items() if v[0] == domain)]
    table(doc, rows)
    table(doc, [w["assessments"], *((n, name, "-", f"{weight}%") for n, (name, weight) in enumerate(c["assessments"].items(), 1))])
    doc.save(path)


def share(c, item) -> F:
    """Course marks an item carries: assessment weight x item marks / marks of the assessment."""
    return F(c["assessments"][item[0]] * item[1], sum(i[1] for i in c["items"] if i[0] == item[0]))


def students(c) -> list[dict]:
    rng, rows = random.Random(c["seed"]), []
    hard = {k: rng.uniform(-0.12, 0.08) for k in c["clos"]}
    for n in range(1, c["size"] + 1):
        ability = rng.gauss(0.9, 0.08)
        marks = [min(i[1], max(0, round(i[1] * rng.gauss(ability + hard[i[2]], 0.08) * 2) / 2)) for i in c["items"]]
        rows.append({"id": 990000 + n, "name": f"Test Student {n:02}", "status": "active", "marks": marks})
    rows[3]["marks"][0] = "absent"
    rows[7]["marks"][-1] = "excused"
    rows[11] |= {"status": "withdrawn", "marks": [None] * len(marks)}
    rows[19] |= {"status": "denied"}
    return rows


def percent(part: int, whole: int) -> str:
    tenths = (2000 * part + whole) // (2 * whole)
    return f"{tenths // 10}.{tenths % 10}%"


def answers(c, people) -> dict:
    each, grades = {}, dict.fromkeys([*(g for _, g in SCALE), "Denied", "In Progress", "Incomplete", "Pass", "Fail", "Withdrawn"], 0)
    for p in people:
        if p["status"] != "active":
            grades[p["status"].capitalize()] += 1
            continue
        got = {i: F(0) if m == "absent" else F(str(m)) / c["items"][i][1] * share(c, c["items"][i]) for i, m in enumerate(p["marks"]) if m != "excused"}
        each[p["id"]] = {}
        for code in c["clos"]:
            mine = [i for i in got if c["items"][i][2] == code]
            if mine:
                each[p["id"]][code] = sum(got[i] for i in mine) >= F(8, 10) * sum(share(c, c["items"][i]) for i in mine)
        if len(got) < len(c["items"]):
            grades["Incomplete"] += 1
            continue
        grade = next(g for low, g in SCALE if sum(got.values()) >= low)
        grades[grade] += 1
        grades["Fail" if grade == "F" else "Pass"] += 1
    clos = {}
    for code, v in c["clos"].items():
        marks = [s[code] for s in each.values() if code in s]
        clos[code] = {"achieved": sum(marks), "counted": len(marks), "target": f"{v[3]}.0%", "actual": percent(sum(marks), len(marks)),
                      "met": F(sum(marks), len(marks)) >= F(v[3], 100)}  # fmt: skip
    return {"started": len(people), "grades": {g: [n, percent(n, len(people))] for g, n in grades.items()}, "clos": clos, "students": each}


def report(c, a, path):
    """The figures the finished report must show. Its wording has no single right answer, so it is left out."""
    doc = new(c)
    doc.add_heading("Course Report: correct figures", 0)
    table(doc, [*zip(c["words"]["facts"], c["facts"]), ("Students who started", a["started"])])
    table(doc, [("Grade", "Students", "Percentage"), *((g, *v) for g, v in a["grades"].items())])
    table(doc, [("CLO", "Outcome", "Target", "Actual", "Met"),
                *((k, c["clos"][k][1], v["target"], v["actual"], "Yes" if v["met"] else "No") for k, v in a["clos"].items())])  # fmt: skip
    doc.save(path)


def main(names: list[str]) -> None:
    for name in names or COURSES:
        c = COURSES[name]
        out = HERE / name
        out.mkdir(exist_ok=True)
        assert sum(c["assessments"].values()) == 100 and {i[2] for i in c["items"]} == set(c["clos"])
        specification(c, out / "specification.docx")
        for file, (_, lines) in c["papers"].items():
            doc = new(c)
            for line in lines:
                table(doc, line) if isinstance(line, list) else doc.add_paragraph(line)
            doc.save(out / f"{file}.docx")
        people = students(c)
        wb = Workbook()
        for row in [("Student ID", "Student Name"), *((p["id"], p["name"]) for p in people)]:
            wb.active.append(row)
        wb.save(out / "class-list.xlsx")
        wb = Workbook()
        wb.active.append(["Student ID", "Status", *(f"{i[0]}: {i[3]}" for i in c["items"])])
        for p in people:
            wb.active.append([p["id"], p["status"], *p["marks"]])
        wb.save(out / "marks.xlsx")
        a = answers(c, people)
        report(c, a, out / "correct-report.docx")
        (out / "answers.json").write_text(json.dumps(a, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(name, len(c["items"]), "questions,", len(people), "students,", {k: v["actual"] for k, v in a["clos"].items()})


if __name__ == "__main__":
    main(sys.argv[1:])
