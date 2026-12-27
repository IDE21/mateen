"""Take each synthetic course from its files to the finished report, and compare every step with the answers.

The part of the instructor is played with the answer key: wrong or empty outcomes are corrected and counted.
Run from core/: uv run python ../examples/synthetic-courses/run.py MODEL.gguf OUT_FOLDER [COURSE ...]
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from courses import COURSES
from docx import Document
from openpyxl import load_workbook

from mateen.cli import main as mateen
from mateen.review import add, change, confirm, view

HERE = Path(__file__).parent


def run(command: str, *args) -> float:
    began = time.time()
    if code := mateen([command, *map(str, args)]):
        raise SystemExit(f"mateen {command} ended with {code}")
    return time.time() - began


def rows(book: Path) -> list[dict]:
    return view(book)["questions"]


def check_reading(c: dict, book: Path) -> tuple[Counter, list[tuple[str, str]]]:
    """Compare the questions with the key, correct them as the instructor would, and pair each with its item."""
    n, items, misses = Counter(), [], []
    for assessment, marks, outcome, words in c["items"]:
        found = [q for q in rows(book) if words in q["text"] and q["assessment"] == assessment]
        exact = len(found) == 1 and sum(i[3] in found[0]["text"] for i in c["items"]) == 1
        n["questions read"] += exact
        if not exact:
            before = {q["row"] for q in rows(book)}
            add(book, "questions")
            q = next(q for q in rows(book) if q["row"] not in before)
            for field, value in (("assessment", assessment), ("text", words), ("marks", str(marks))):
                change(book, "questions", q["row"], field, value)
        else:
            q = found[0]
            n["marks read"] += q["marks"] == str(marks)
            change(book, "questions", q["row"], "marks", str(marks))
            whole = "No question file" in q["note"]
            n["whole assessment, not asked" if whole else "right" if q["outcome"] == outcome else "wrong" if q["outcome"] else "empty"] += 1
            if q["outcome"] != outcome and not whole:
                misses.append(f"{outcome} but {q['outcome'] or 'empty'} ({q['note'][-12:].strip()}): {words}")
            n["warned"] += q["odd"]
        change(book, "questions", q["row"], "outcome", outcome)
        items.append(q["item"])
    n["left over"] = len(rows(book)) - len(items)
    for m in misses:
        print("   ", m)
    return n, items


def finish_check(c: dict, book: Path) -> None:
    facts = {"academic_year": "2026-2027", "semester": "First", "instructor": "Example", "coordinator": "Example", "section": "01",
             "mastery_threshold": "80%", "source": "Synthetic policy"}  # fmt: skip
    for field, value in facts.items():
        change(book, "course", 0, field, value)
    for clo in view(book)["clos"]:
        change(book, "clos", clo["row"], "target", f"{c['clos'][clo['code']][3]}%")
    change(book, "course", 0, "checked", "yes")
    confirm(book, [q["row"] for q in rows(book)])


def type_marks(folder: Path, grades: Path, items: list[str]) -> None:
    marks = {r[0]: r[1:] for r in load_workbook(folder / "marks.xlsx").active.iter_rows(min_row=2, values_only=True)}
    wb = load_workbook(grades)
    ws = wb["Grades"]
    at = {c.value: c.column for c in ws[1]}
    for row in range(2, ws.max_row + 1):
        status, *values = marks[int(ws.cell(row, at["student_id"]).value)]
        ws.cell(row, at["status"]).value = status
        for item, value in zip(items, values, strict=True):
            ws.cell(row, at[item]).value = value
    wb.save(grades)


def check_figures(folder: Path, out: Path, grades: Path) -> tuple[int, int]:
    """Every figure of the report and every student's outcome, against the answers."""
    want = json.loads((folder / "answers.json").read_text(encoding="utf-8"))
    pairs = []
    tables = [[[c.text for c in r.cells] for r in t.rows] for t in Document(next(out.glob("*.docx"))).tables]
    shown = dict(zip(tables[1][0][1:], zip(tables[1][1][1:], tables[1][2][1:])))
    pairs += [(shown.get(g), (str(n), p)) for g, (n, p) in want["grades"].items()]
    levels = {r[0]: (r[4], r[5]) for r in tables[2]}
    pairs += [(levels.get(k), (v["target"], f"{v['actual']}\n({v['achieved']} of {v['counted']})")) for k, v in want["clos"].items()]
    audit = {c["code"]: c for c in json.loads((out / "audit.json").read_text(encoding="utf-8"))["clos"]}
    pairs += [((audit[k]["achieved"], audit[k]["counted"], audit[k]["met_target"]), (v["achieved"], v["counted"], v["met"])) for k, v in want["clos"].items()]
    for a, b in pairs:
        if a != b:
            print("    WRONG figure:", a, "should be", b)
    return sum(a == b for a, b in pairs), len(pairs)


def main(model: Path | None, out: Path, only: tuple[str, ...] = tuple(COURSES)) -> Counter:
    """Without a model every outcome is empty and there are no suggestions; the rest is compared all the same."""
    total, use = Counter(), ("--model", model) if model else ()
    for name in only:
        c = COURSES[name]
        folder, work = HERE / name, out / name
        work.mkdir(parents=True)
        print(f"\n## {name}", flush=True)
        book, grades, drafts = work / "course.xlsx", work / "grades.xlsx", work / "drafts.xlsx"
        took = run("read", folder / "specification.docx", *(folder / f"{p}.docx" for p in c["papers"]), *use, "--out", book)
        seen = view(book)
        spec = [(x["code"], x["domain"], x["text"], x["plo"]) for x in seen["clos"]] == [(k, *v[:3]) for k, v in c["clos"].items()]
        spec &= {a["name"]: a["weight"] for a in seen["assessments"]} == {k: str(v) for k, v in c["assessments"].items()}
        n, items = check_reading(c, book)
        finish_check(c, book)
        run("template", book, "--students", folder / "class-list.xlsx", "--out", grades)
        type_marks(folder, grades, items)
        writing = run("draft", book, grades, *use, "--out", drafts) if model else 0
        run("build", book, grades, "--out", work / "out")
        good, every = check_figures(folder, work / "out", grades)
        print(f"specification right: {spec}; of {len(items)} questions: {dict(n)}; figures right: {good} of {every}; "
              f"read and linked in {took:.0f} s, suggestions in {writing:.0f} s", flush=True)  # fmt: skip
        total += n + Counter({"questions": len(items), "figures right": good, "figures": every, "specification right": spec})
    print("\nAll courses:", dict(total))
    return total


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), tuple(sys.argv[3:]) or tuple(COURSES))
