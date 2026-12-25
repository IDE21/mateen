"""Tests 2 and 3, without the model: the time to read files and to write the outputs of a large course."""

import random
import time
from fractions import Fraction as F

from docx import Document
from test_figures import compare, course, write

from mateen.cli import build, read_files

SPECIFICATION = "../examples/synthetic-courses/nursing-en/specification.docx"


def test_sixty_questions_and_three_hundred_students(tmp_path):
    rng, c = random.Random(3), course(1, 3)
    c["items"] = [[n % len(c["weights"]), F(10), c["clos"][n % len(c["clos"])]] for n in range(60)]
    c["students"] = [("active", [F(rng.randint(0, 40), 4) for _ in range(60)]) for _ in range(300)]
    files = write(c, tmp_path)
    start = time.perf_counter()
    build(*files, tmp_path / "out", None, lambda note: None)
    took = time.perf_counter() - start
    print(f"\noutputs for 60 questions and 300 students: {took:.1f} s")
    assert not compare(c, tmp_path / "out")
    assert took < 10


def test_sixty_questions_are_read_quickly(tmp_path):
    papers = []
    for name in ("Midterm Exam", "Final Exam"):
        paper = Document()
        for n in range(1, 31):
            paper.add_paragraph(f"Question {n} (2 marks): Explain step {n} of the {name.lower()} case in your own words.")
        papers.append(tmp_path / f"{name}.docx")
        paper.save(papers[-1])
    start = time.perf_counter()
    _, questions = read_files(SPECIFICATION, papers)
    took = time.perf_counter() - start
    print(f"\nfiles with 60 questions: {took:.1f} s")
    assert len(questions) == 60 and all(q.marks == 2 for q in questions)
    assert took < 2
