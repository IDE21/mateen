"""A whole invented course to try Mateen on. examples/golden-course/app_example.py makes its files.

It works on copies in a folder of the system for short-lived files, and nothing of it reaches the instructor's own course.
"""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).parent / "invented"
FILES = ("course.xlsx", "grades.xlsx", "survey.xlsx")


class Example:
    def __init__(self):
        self._home = TemporaryDirectory(prefix="Mateen-example-", ignore_cleanup_errors=True)  # a file open in Word may stay behind on Windows
        self._folder = Path(self._home.name)
        for name in FILES:
            shutil.copyfile(HERE / name, self._folder / name)
        self.course, self.grades, self.survey = (self._folder / name for name in FILES)

    def has(self, path: Path | None) -> bool:
        return path is not None and path.is_relative_to(self._folder)

    def close(self) -> None:
        self._home.cleanup()
