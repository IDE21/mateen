"""Make the example inside the app from this course: src/mateen/invented. Everything in it is invented.

Run from core/: uv run python ../examples/golden-course/app_example.py
Two questions wait for a yes, and the survey waits to be counted, so that whoever tries Mateen does what an instructor does.
"""

import datetime
import json
import random
import shutil
from pathlib import Path

from openpyxl import Workbook, load_workbook

from mateen.check import write_check
from mateen.intake import read_questions, read_specification
from mateen.propose import propose

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "core" / "src" / "mateen" / "invented"
ANSWERS = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
FACTS = {
    "title": "Database Systems (invented example)", "academic_year": "2026-2027", "semester": "First", "instructor": "Example Instructor",
    "coordinator": "Example Coordinator", "section": "01", "mastery_threshold": 0.8, "source": "Synthetic course policy",
    "location": "Main campus", "sections": 1, "first_offering": "yes", "checked": "yes",
}  # fmt: skip
WAITING = ("quiz_2", "final_q5")  # for the yes of whoever tries it
MISSED = ("Transactions and concurrency", "Two lectures fell on a public holiday.", "Small: outcome 1.1 was also measured in the quizzes.", "A recorded lecture and a home exercise.")
ASKED = ("The aims of the course were clear", "The instructor explained the topics well", "The exams matched what was taught", "The laboratory had what we needed", "The assignments helped me understand")
SAID = ("Strongly agree", "Agree", "Neutral", "Disagree", "Strongly disagree")
SHARES = ((14, 12, 4, 2, 0), (16, 11, 3, 1, 1), (9, 13, 6, 3, 1), (4, 7, 8, 9, 4), (11, 13, 5, 2, 1))
WISHES = ("More time in the laboratory", "Worked examples before the exam", "Shorter project reports")


def course(path: Path) -> None:
    spec = read_specification(HERE / "specification.docx")
    found = read_questions(HERE / "questions.docx", [a.name for a in spec.assessments], [c.code for c in spec.clos])
    outcome = {q.text: ANSWERS["item_clo"][q.label] for q in found}
    write_check(path, spec, propose(found, spec.clos, lambda o, question, schema, seed: {"answer": "yes", "outcome": next(c for t, c in outcome.items() if t in question)}), "example")
    wb = load_workbook(path)
    for row in wb["Course"].iter_rows(min_row=2):
        if row[0].value in FACTS:
            row[2].value = FACTS[row[0].value]
    for row in wb["Outcomes"].iter_rows(min_row=2):
        if row[0].value:
            row[4].value = int(ANSWERS["shown"]["clos"][row[0].value][0].split(".")[0]) / 100
    for row in wb["Questions"].iter_rows(min_row=2):
        if row[0].value and not any(c.value in WAITING for c in row):
            row[7].value = "yes"
    for row in wb["Topics"].iter_rows(min_row=2):
        if row[0].value == MISSED[0]:
            row[1].value, row[2].value, row[3].value, row[4].value = "no", *MISSED[1:]
        elif row[0].value:
            row[1].value = "yes"
    wb.save(path)


def survey(path: Path) -> None:
    """32 answers. There is no name or number in it, not even an invented one."""
    mix = random.Random(3315)
    columns = [[said for said, n in zip(SAID, share, strict=True) for _ in range(n)] for share in SHARES]
    for c in columns:
        mix.shuffle(c)
    wb = Workbook()
    wb.active.append(["Timestamp", *ASKED, "What would you change?"])
    for n, row in enumerate(zip(*columns, strict=True)):
        wb.active.append([datetime.datetime(2026, 12, 10, 9, n), *row, WISHES[n % 3] if n % 5 == 0 else None])
    wb.save(path)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    course(OUT / "course.xlsx")
    shutil.copyfile(HERE / "grades.xlsx", OUT / "grades.xlsx")
    survey(OUT / "survey.xlsx")
