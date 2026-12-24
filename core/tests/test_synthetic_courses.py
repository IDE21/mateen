"""Three invented courses written the way instructors write: from the Word files to the report, against answers made without Mateen."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "examples" / "synthetic-courses"))
from courses import COURSES
from run import main


@pytest.mark.parametrize("name", COURSES)
def test_every_question_and_every_figure(name, tmp_path):
    n = main(None, tmp_path / "out", (name,))
    items = len(COURSES[name]["items"])
    assert n["specification right"] == 1
    assert (n["questions read"], n["marks read"], n["left over"]) == (items, items, 0)
    assert n["figures right"] == n["figures"] == 27
