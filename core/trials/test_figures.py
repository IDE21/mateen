"""Test 8. Random courses against a second calculation that shares no code with Mateen.

Levels: ordinary courses; one or two students, marks exactly at the limit, halves and thirds; everything excused, zero marks,
odd limits and long names. MATEEN_COURSES sets how many of each. Every figure of the report, audit.json and the workbook is compared.
"""

import json
import os
import random
import shutil
import subprocess
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction as F
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook

from mateen.cli import build

MANY = int(os.environ.get("MATEEN_COURSES", "8"))
SCALE = ((95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (75, "C+"), (70, "C"), (65, "D+"), (60, "D"), (0, "F"))


def course(level: int, seed: int) -> dict:
    rng = random.Random(level * 100_000 + seed)
    cuts = sorted(rng.sample(range(1, 100), rng.randint(0, 4)))
    weights = [b - a for a, b in zip([0, *cuts], [*cuts, 100])]
    if level > 1 and len(weights) > 1 and rng.random() < 0.4:  # 12.5 and 87.5
        weights[0] += F(1, 2)
        weights[1] -= F(1, 2)
    clos = [f"{d}.{n}" for d in (1, 2, 3) for n in range(1, rng.randint(1, 3) + 1)][: rng.randint(2, 7)]
    items = []
    for a in range(len(weights)):
        for _ in range(rng.randint(1, 5)):
            items.append([a, F(rng.randint(1, 60), 2) if level > 1 else F(rng.randint(2, 30)), rng.choice(clos)])
    for code in clos:  # every outcome needs a question
        if not any(i[2] == code for i in items):
            items.append([rng.randrange(len(weights)), F(rng.randint(2, 10)), code])
    limit = F(rng.choice((50, 60, 70, 75, 80, 85, 90)), 100) if level < 3 else F(rng.randint(300, 1000), 1000)
    size = rng.randint(5, 40) if level == 1 else rng.choice((1, 1, 2, 3, 60)) if level == 2 else rng.choice((1, 4, 25))
    students = []
    for _ in range(size):
        status = rng.choices(("active", "withdrawn", "denied", "in progress", "incomplete"), (90, 4, 2, 2, 2))[0]
        marks = []
        for _, top, _ in items:
            kind = rng.random()
            if kind < 0.05 * level:
                marks.append("absent")
            elif kind < 0.09 * level:
                marks.append("excused")
            elif kind < 0.4 and level > 1:
                marks.append(top * limit if (top * limit * 100).denominator == 1 else top)  # exactly at the limit
            elif kind < 0.5 and level == 3:
                marks.append(F(0))
            else:
                marks.append(min(top, F(round(float(top) * rng.betavariate(5, 2) * 4), 4)))
        if level == 3 and rng.random() < 0.15:
            marks = ["excused"] * len(items)
        students.append((status, marks))
    return {"weights": weights, "clos": clos, "items": items, "limit": limit, "students": students,
            "targets": {c: F(rng.choice((50, 65, 70, 75, 80, 100)), 100) if rng.random() < 0.8 else None for c in clos}}  # fmt: skip


def answers(c: dict) -> dict:
    """The rules again, from the words of examples/golden-course/README.md."""
    sums = [sum(i[1] for i in c["items"] if i[0] == a) for a in range(len(c["weights"]))]
    share = [F(c["weights"][a]) * top / sums[a] for a, top, _ in c["items"]]
    counted, achieved = dict.fromkeys(c["clos"], 0), dict.fromkeys(c["clos"], 0)
    grades = dict.fromkeys([g for _, g in SCALE] + ["Denied", "In Progress", "Incomplete", "Pass", "Fail", "Withdrawn"], 0)
    for status, marks in c["students"]:
        if status != "active":
            grades[status.title()] += 1
            continue
        got = [None if m == "excused" else F(0) if m == "absent" else m / i[1] * s for m, i, s in zip(marks, c["items"], share)]
        for code in c["clos"]:
            mine = [n for n, i in enumerate(c["items"]) if i[2] == code and got[n] is not None]
            if mine:
                counted[code] += 1
                achieved[code] += sum(got[n] for n in mine) >= c["limit"] * sum(share[n] for n in mine)
        if None in got:
            grades["Incomplete"] += 1
            continue
        letter = next(g for low, g in SCALE if sum(got) >= low)
        grades[letter] += 1
        grades["Fail" if letter == "F" else "Pass"] += 1
    return {"counted": counted, "achieved": achieved, "grades": grades}


def tenth(part: int, whole: int) -> str:
    return f"{(Decimal(part) * 100 / Decimal(whole)).quantize(Decimal('0.1'), ROUND_HALF_UP)}%"


def write(c: dict, folder: Path) -> tuple[Path, Path]:
    facts = ("code", "title", "program", "department", "college", "institution", "academic_year", "semester", "instructor", "coordinator", "section")
    lines = ["[course]", *(f'{f} = "Synthetic {f}"' for f in facts), "[policy]", f"mastery_threshold = {float(c['limit'])}", 'source = "Synthetic"']
    for n, w in enumerate(c["weights"]):
        lines += ["[[assessments]]", f'id = "a{n}"', f'name = "Assessment {n}"', f"weight = {float(w):g}"]
    for code in c["clos"]:
        target = c["targets"][code]
        lines += ["[[clos]]", f'code = "{code}"', f'domain = "{dict(zip("123", ("knowledge", "skills", "values")))[code[0]]}"', f'text = "Outcome {code}"', 'plo = "K1"',
                  *([f"target = {float(target)}"] if target is not None else [])]  # fmt: skip
    for n, (a, top, code) in enumerate(c["items"]):
        lines += ["[[items]]", f'id = "i{n}"', f'assessment = "a{a}"', f"max = {float(top):g}", f'clo = "{code}"']
    (folder / "course.toml").write_text("\n".join(lines), encoding="utf-8")
    wb = Workbook()
    wb.active.title = "Grades"
    wb.active.append(["student_key", "status", *(f"i{n}" for n in range(len(c["items"])))])
    for n, (status, marks) in enumerate(c["students"], 1):
        wb.active.append([f"S{n}", status, *(m if isinstance(m, str) else float(m) for m in marks)])
    wb.save(folder / "grades.xlsx")
    return folder / "course.toml", folder / "grades.xlsx"


def compare(c: dict, out: Path) -> list[str]:
    want, wrong = answers(c), []
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    if audit["distribution"] != want["grades"]:
        wrong.append(f"grades {audit['distribution']} should be {want['grades']}")
    tables = [[[x.text for x in r.cells] for r in t.rows] for t in Document(next(out.glob("*.docx"))).tables]
    for name, number, part in zip(*(r[1:] for r in tables[1][:3])):
        if (number, part) != (str(want["grades"][name]), tenth(want["grades"][name], len(c["students"]))):
            wrong.append(f"report {name}: {number}, {part}")
    shown = {r[0]: (r[4], r[5]) for r in tables[2]}
    found = {r["code"]: r for r in audit["clos"]}
    for code in c["clos"]:
        yes, all_, target = want["achieved"][code], want["counted"][code], c["targets"][code]
        met = None if target is None or not all_ else F(yes, all_) >= target
        if (found[code]["achieved"], found[code]["counted"], found[code]["met_target"]) != (yes, all_, met):
            wrong.append(f"audit {code}: {found[code]} should be {yes} of {all_}, met {met}")
        text = ("Not provided" if target is None else tenth(target.numerator, target.denominator), tenth(yes, all_) if all_ else "N/A")
        if shown[code] != text:
            wrong.append(f"report {code}: {shown[code]} should be {text}")
    return wrong


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_figure_equals_the_second_calculation(level, tmp_path):
    wrong = []
    for seed in range(MANY):
        c, folder = course(level, seed), tmp_path / str(seed)
        folder.mkdir()
        build(*write(c, folder), folder / "out", None, lambda note: None)
        wrong += [f"course {seed}: {w}" for w in compare(c, folder / "out")]
    assert not wrong, "\n".join(wrong[:10])


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice calculates the formulas")
@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_formulas_give_the_same(level, tmp_path):
    """The workbook calculates by itself. Its floating point must not turn a student at the limit away."""
    (tmp_path / "in").mkdir()
    courses = {}
    for seed in range(MANY):
        courses[seed], folder = course(level, seed), tmp_path / str(seed)
        folder.mkdir()
        build(*write(courses[seed], folder), folder / "out", None, lambda note: None)
        shutil.copy(folder / "out" / "matrix.xlsx", tmp_path / "in" / f"{seed}.xlsx")
    subprocess.run(["soffice", f"-env:UserInstallation={(tmp_path / 'lo').as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir",
                    str(tmp_path / "calc"), *map(str, (tmp_path / "in").iterdir())], check=True, capture_output=True, timeout=300)  # fmt: skip
    wrong = []
    for seed, c in courses.items():
        want, ws = answers(c), load_workbook(tmp_path / "calc" / f"{seed}.xlsx", data_only=True)["Achievement"]
        foot = {r[0].value: r for r in ws.iter_rows() if r[0].value}
        for n, code in enumerate(c["clos"]):
            row = [next((x.value for x in foot[name][1 + 3 * n : 4 + 3 * n] if x.value is not None), None) for name in ("Students achieved", "Students counted")]
            if [int(x or 0) for x in row] != [want["achieved"][code], want["counted"][code]]:
                wrong.append(f"course {seed} {code}: {row} should be {want['achieved'][code]}, {want['counted'][code]}")
    assert not wrong, "\n".join(wrong[:10])
