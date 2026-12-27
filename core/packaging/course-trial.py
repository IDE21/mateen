"""A whole Arabic course for Mateen's own test: course-trial.py make FOLDER [FORM], then Mateen --self-test FOLDER --course, then check FOLDER RESULTS.

The course is invented (examples/synthetic-courses/management-ar). FORM is an empty official form; without one, a stand-in with the same layout is made.
"""

import json
import shutil
import sys
from pathlib import Path

from docx import Document
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
COURSE = ROOT / "examples" / "synthetic-courses" / "management-ar"
sys.path[:0] = [str(ROOT / "examples" / "synthetic-courses"), str(ROOT / "core" / "tests")]


def make(folder: Path, form: Path | None) -> None:
    from courses import COURSES
    from forms import make_form

    folder.mkdir(parents=True)
    course = COURSES["management-ar"]
    papers = [p.name for p in sorted(COURSE.glob("*.docx")) if p.name not in ("correct-report.docx", "specification.docx")]
    for name in (*papers, "specification.docx", "class-list.xlsx"):
        shutil.copy(COURSE / name, folder / name)
    if form:
        shutil.copy(form, folder / "form.docx")
    else:
        make_form(folder / "form.docx", "ar")
    marks = load_workbook(COURSE / "marks.xlsx").active.iter_rows(min_row=2, values_only=True)
    trial = {
        "files": ["specification.docx", *papers, "class-list.xlsx"],
        "links": [{"assessment": a, "marks": str(m), "outcome": o, "words": w} for a, m, o, w in course["items"]],
        "targets": {code: f"{clo[3]}%" for code, clo in course["clos"].items()},
        "marks": {str(number): list(rest) for number, *rest in marks},
    }
    (folder / "trial.json").write_text(json.dumps(trial, ensure_ascii=False), encoding="utf-8")


def check(folder: Path, results: Path) -> None:
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    results.mkdir(parents=True, exist_ok=True)
    shutil.copy(folder / "result.json", results / "course.json")
    assert result["ok"], result.get("error") or result["status"]["problems"]
    for made in (p for p in folder.iterdir() if p.is_dir()):
        shutil.copytree(made, results / made.name, dirs_exist_ok=True)
    want, status = json.loads((COURSE / "answers.json").read_text(encoding="utf-8"))["clos"], result["status"]
    names = {kind: name for name, kind in status["kinds"].items()}
    assert list(status["kinds"].values()) == ["form", "report", "matrix", "audit"], status["kinds"]
    out = folder / status["folder"]
    assert {p.name for p in out.iterdir()} == set(names.values()) and status["folder"] == "مخرجات متين 2", status["folder"]
    said = {r["code"]: (r["actual"], r["met"], r["count"]) for r in status["results"]}
    assert said == {k: (v["actual"], v["met"], [v["achieved"], v["counted"]]) for k, v in want.items()}, said
    audit = {c["code"]: (c["achieved"], c["counted"], c["met_target"]) for c in json.loads((out / names["audit"]).read_text(encoding="utf-8"))["clos"]}
    assert audit == {k: (v["achieved"], v["counted"], v["met"]) for k, v in want.items()}, audit
    for kind in ("form", "report"):
        text = " ".join(c.text for t in Document(out / names[kind]).tables for r in t.rows for c in r.cells)
        missing = [v["actual"] for v in want.values() if v["actual"].rstrip("%") not in text]
        assert not missing, f"{kind}: {missing}"
    assert load_workbook(out / names["matrix"]).sheetnames
    assert "الطلاب 36، وينحسب منهم 34" in result["seen"], result["seen"]
    kept = {r["item"]: r["files"] for r in result["course_file"]["rows"]}
    assert kept["report"] and kept["measurement"] and kept["exams"], kept
    print(f"course passed: {len(want)} outcomes as expected, {', '.join(names.values())}")


if __name__ == "__main__":
    what, folder, *rest = sys.argv[1:]
    make(Path(folder), Path(rest[0]) if rest else None) if what == "make" else check(Path(folder), Path(rest[0]))
