"""Test 10. Exam layouts, level by level. Pass: at least 95% of the marks right, and never a silent mistake."""

import os

import pytest
from papers import LEVELS, mixed_paper, random_paper
from score import judge, read

MANY = int(os.environ.get("MATEEN_COURSES", "8")) * 5


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_layouts(level, tmp_path):
    makers = LEVELS.get(level) or [lambda seed=seed: (random_paper if level == 3 else mixed_paper)(seed) for seed in range(2000, 2000 + MANY)]
    right = every = 0
    silent = []
    for make in makers:
        doc, key = make()
        doc.save(tmp_path / "midterm.docx")
        good, _, bad = judge(read(tmp_path / "midterm.docx"), key)
        right, every, silent = right + good, every + len(key), silent + bad
    assert not silent and right >= 0.95 * every, (right, every, silent[:5])
