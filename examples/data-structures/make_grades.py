"""Generate the synthetic grades.xlsx. No real student is represented.

Run from core/: uv run python ../examples/data-structures/make_grades.py
"""

import random
from pathlib import Path

from openpyxl import Workbook

from mateen.inputs import load_course

here = Path(__file__).parent
course = load_course(here / "course.toml")
rng = random.Random(1448)

wb = Workbook()
ws = wb.active
ws.title = "Grades"
ws.append(["student_key", "status", *(i.id for i in course.items)])
for n in range(1, 31):
    level = min(1.0, max(0.4, rng.gauss(0.86, 0.1)))
    scores = [
        round(float(i.max) * min(1.0, max(0.0, rng.gauss(level, 0.08))) * 2) / 2
        for i in course.items
    ]
    ws.append([f"S{n:03}", "active", *scores])

columns = {c.value: c.column for c in ws[1]}
ws.cell(8, columns["quiz_2"], "absent")
ws.cell(15, columns["lab_1"], "excused")
for col in range(3, ws.max_column + 1):
    ws.cell(24, col).value = None
ws.cell(24, 2, "withdrawn")
wb.save(here / "grades.xlsx")
