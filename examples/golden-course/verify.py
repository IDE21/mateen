"""Recompute the answers from grades.xlsx in two ways that share no code, and check the course rules.

1. Exact fractions, straight from the rules in README.md.
2. A workbook of Excel formulas, calculated by LibreOffice.
Then break one rule at a time, to prove that the answers notice each mistake.

Run from core/: uv run python ../examples/golden-course/verify.py
"""

import json
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction as F
from pathlib import Path

from design import ASSESSMENTS, CLOS, ITEMS, SHOWN
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter as L

HERE = Path(__file__).parent
ANSWERS = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
SCALE = [(95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (75, "C+"), (70, "C"), (65, "D+"), (60, "D"), (0, "F")]
RULES = dict(limit=F(8, 10), strict=False, absent_zero=True, excused_out=True, weighted=True, whole_marks=False, everyone=False)


def rows() -> list[dict]:
    ws = load_workbook(HERE / "grades.xlsx")["Grades"]
    heads = [c.value for c in ws[1]]
    return [dict(zip(heads, r)) for r in ws.iter_rows(min_row=2, values_only=True)]


def shown(part: int, whole: int) -> str:
    """One decimal, halves up, in whole numbers only."""
    tenths = (2000 * part + whole) // (2 * whole)
    return f"{tenths // 10}.{tenths % 10}%"


def by_fractions(people: list[dict], **change) -> dict:
    rule = RULES | change
    out = {"clos": {}, "grades": dict.fromkeys(SHOWN["grades"], 0), "students": {}}
    active = [p for p in people if p["status"] == "active" or (rule["everyone"] and p["quiz_1"] is not None)]
    for code in CLOS:
        won = counted = 0
        for p in active:
            got = room = F(0)
            for item, (_, top, clo, carries, _) in ITEMS.items():
                mark, worth = p[item], F(carries) if rule["weighted"] else F(top)
                if clo != code or (mark == "excused" and rule["excused_out"]) or (mark == "absent" and not rule["absent_zero"]):
                    continue
                room += worth
                got += 0 if mark in ("absent", "excused", None) else F(str(mark)) / top * worth
            if room:
                ok = got > rule["limit"] * room if rule["strict"] else got >= rule["limit"] * room
                counted, won = counted + 1, won + ok
                out["students"].setdefault(p["student_key"], {})[code] = ok
        out["clos"][code] = (won, counted)
    grades = out["grades"]
    for p in people:
        if p["status"] != "active":
            grades[p["status"].capitalize()] += 1
        elif "excused" in p.values():
            grades["Incomplete"] += 1
        else:
            total = sum(F(str(p[i])) * item[3] / item[1] for i, item in ITEMS.items() if p[i] != "absent")
            total = F(int(total + F(1, 2))) if rule["whole_marks"] else total
            grade = next(g for low, g in SCALE if total >= low)
            grades[grade] += 1
            grades["Fail" if grade == "F" else "Pass"] += 1
    return out


def by_formulas(people: list[dict]) -> dict:
    """Same questions, asked in Excel: marks to course marks, SUMIF by outcome, LOOKUP for the grade."""
    wb = Workbook()
    ws = wb.active
    items = list(ITEMS)
    n, first, last = len(items), 5, 4 + len(people)
    a, z = L(3), L(2 + n)  # raw marks
    p0, p1 = L(3 + n), L(2 + 2 * n)  # course marks
    r0, r1 = L(3 + 2 * n), L(2 + 3 * n)  # course marks available
    for k, i in enumerate(items):
        for block in range(3):
            ws.cell(1, 3 + k + block * n, "c" + ITEMS[i][2])
            ws.cell(2, 3 + k + block * n, ITEMS[i][1])
            ws.cell(3, 3 + k + block * n, ITEMS[i][3])
    t = 3 + 3 * n
    for r, p in enumerate(people, first):
        ws.cell(r, 1, p["student_key"])
        ws.cell(r, 2, p["status"])
        for k, i in enumerate(items):
            c = L(3 + k)
            ws.cell(r, 3 + k, p[i])
            ws.cell(r, 3 + n + k, f"=IF(ISNUMBER({c}{r}),{c}{r}*{c}$3/{c}$2,0)")
            ws.cell(r, 3 + 2 * n + k, f'=IF({c}{r}="excused",0,{c}$3)')
        ws.cell(r, t, f"=ROUND(SUM({p0}{r}:{p1}{r}),6)")
        ws.cell(r, t + 1, f'=IF($B{r}<>"active",$B{r},IF(COUNTIF({a}{r}:{z}{r},"excused")>0,"incomplete",'
                          f'LOOKUP({L(t)}{r},{{0,60,65,70,75,80,85,90,95}},{{"F","D","D+","C","C+","B","B+","A","A+"}})))')  # fmt: skip
        for k, code in enumerate(CLOS):
            got = f'SUMIF({p0}$1:{p1}$1,"c{code}",{p0}{r}:{p1}{r})'
            room = f'SUMIF({r0}$1:{r1}$1,"c{code}",{r0}{r}:{r1}{r})'
            ws.cell(r, t + 2 + k, f'=IF($B{r}<>"active","",IF({room}=0,"",IF(ROUND({got}/{room},9)>=0.8,1,0)))')
    foot = last + 1
    for k in range(len(CLOS)):
        c = L(t + 2 + k)
        ws.cell(foot, t + 2 + k, f"=SUM({c}{first}:{c}{last})")
        ws.cell(foot + 1, t + 2 + k, f"=COUNT({c}{first}:{c}{last})")
        ws.cell(foot + 2, t + 2 + k, f'=TEXT(ROUND({c}{foot}/{c}{foot + 1}*100,1),"0.0")&"%"')
    with tempfile.TemporaryDirectory() as tmp:
        wb.save(Path(tmp) / "check.xlsx")
        subprocess.run(
            [shutil.which("soffice"), f"-env:UserInstallation={(Path(tmp) / 'lo').as_uri()}", "--headless",
             "--convert-to", "xlsx", "--outdir", f"{tmp}/out", f"{tmp}/check.xlsx"],
            check=True, capture_output=True, timeout=120,
        )  # fmt: skip
        ws = load_workbook(Path(tmp) / "out" / "check.xlsx", data_only=True).active
    grades = dict.fromkeys(SHOWN["grades"], 0)
    for r in range(first, last + 1):
        g = ws.cell(r, t + 1).value
        g = g.capitalize() if g in ("denied", "withdrawn", "incomplete") else g
        grades[g] += 1
        if g in dict((x, 0) for _, x in SCALE):
            grades["Fail" if g == "F" else "Pass"] += 1
    return {
        "clos": {c: (ws.cell(foot, t + 2 + k).value, ws.cell(foot + 1, t + 2 + k).value) for k, c in enumerate(CLOS)},
        "shown": {c: ws.cell(foot + 2, t + 2 + k).value for k, c in enumerate(CLOS)},
        "grades": grades,
        "students": {
            ws.cell(r, 1).value: {c: bool(v) for k, c in enumerate(CLOS) if (v := ws.cell(r, t + 2 + k).value) in (0, 1)}
            for r in range(first, last + 1) if ws.cell(r, 2).value == "active"
        },
    }  # fmt: skip


def main() -> int:
    people, bad = rows(), []

    def check(name: str, got, want) -> None:
        print(("ok    " if got == want else "WRONG ") + name + ("" if got == want else f": {got} != {want}"))
        if got != want:
            bad.append(name)

    counts = {c: (v["achieved"], v["counted"]) for c, v in ANSWERS["achieved"].items()}
    grades = {g: int(n) for g, (n, _) in SHOWN["grades"].items()}
    each = {k: {c: v for c, v in s.items() if v is not None} for k, s in ANSWERS["students"].items()}
    one, two = by_fractions(people), by_formulas(people)
    for name, way in (("fractions", one), ("formulas", two)):
        check(f"{name}: students per outcome", way["clos"], counts)
        check(f"{name}: each student and outcome ({sum(map(len, each.values()))})", way["students"], each)
        check(f"{name}: grade distribution", way["grades"], grades)
    check("percentages of the outcomes", {c: shown(*v) for c, v in one["clos"].items()}, {c: v[1] for c, v in SHOWN["clos"].items()})
    check("the same percentages by formula", two["shown"], {c: v[1] for c, v in SHOWN["clos"].items()})
    check("percentages of the grades", {g: shown(n, len(people)) for g, n in one["grades"].items()}, {g: v[1] for g, v in SHOWN["grades"].items()})
    met = {c: "Yes" if F(w, n) >= F(CLOS[c][3], 100) else "No" for c, (w, n) in one["clos"].items()}
    check("target met", met, {c: v[2] for c, v in SHOWN["clos"].items()})

    check("assessment weights add up to 100", sum(a[1] for a in ASSESSMENTS.values()), 100)
    for key, (_, weight, _) in ASSESSMENTS.items():
        mine = [i for i in ITEMS.values() if i[0] == key]
        check(f"{key}: item weights follow the maximum marks", [F(i[3]) for i in mine], [F(weight * i[1], sum(x[1] for x in mine)) for i in mine])
    check("every outcome is measured", {i[2] for i in ITEMS.values()}, set(CLOS))
    heads = {"1": "knowledge", "2": "skills", "3": "values"}
    check("codes follow the domains 1, 2, 3", [heads[c[0]] for c in CLOS], [c[0] for c in CLOS.values()])

    changes = {
        "more than 80% instead of at least": dict(strict=True),
        "absent left out": dict(absent_zero=False),
        "excused counted as 0": dict(excused_out=False),
        "raw marks instead of weights": dict(weighted=False),
        "totals rounded to whole marks": dict(whole_marks=True),
        "withdrawn and denied counted": dict(everyone=True),
        "limit 70% instead of 80%": dict(limit=F(7, 10)),
    }
    for name, change in changes.items():
        wrong = by_fractions(people, **change)
        check(f"noticed: {name}", wrong["students"] != one["students"] or wrong["grades"] != one["grades"], True)
    print("\nAll checks passed." if not bad else f"\n{len(bad)} checks failed.")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
