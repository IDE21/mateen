"""Mateen in a window: read the course files, check them, make the report, open it.

A trial of the desktop app: one report, with or without the model on this computer.
The page can call the public methods of App and nothing else. It is given file names, never places.
"""

import os
import subprocess
import sys
import threading
from base64 import b64encode
from pathlib import Path

from . import review
from .check import write_check
from .cli import build, load, read_files
from .drafts import fingerprint, places, suggest, write_drafts
from .engine import LINKING, EngineError, LocalModel
from .inputs import load_course
from .model import InputError
from .propose import propose
from .roster import load_roster
from .template import write_template

HERE = Path(__file__).parent
KINDS = {  # what the page may ask for, and the file types offered
    "specification": ("Word (*.docx)",),
    "papers": ("Word (*.docx)",),  # one or more
    "students": ("Excel (*.xlsx)",),
    "course": ("Course file (*.toml;*.xlsx)",),
    "grades": ("Excel (*.xlsx)",),
    "drafts": ("Excel (*.xlsx)",),
    "model": ("Model (*.gguf)",),
}


def _bundled_engine() -> str:
    """llama-server beside the packed program, or the installed one."""
    name = "llama-server.exe" if os.name == "nt" else "llama-server"
    packed = Path(getattr(sys, "_MEIPASS", HERE)) / "engine" / name
    return str(packed) if packed.is_file() else "llama-server"


def _open(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=False)


def _new_folder(beside: Path) -> Path:
    """A folder of its own for each run, so a file the instructor edited is never replaced."""
    n = 1
    while True:
        folder = beside / ("Mateen output" if n == 1 else f"Mateen output {n}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            n += 1


def _new_file(beside: Path, name: str) -> Path:
    """name.xlsx, or name 2.xlsx: an earlier file is never replaced."""
    n, path = 1, beside / f"{name}.xlsx"
    while path.exists():
        n += 1
        path = beside / f"{name} {n}.xlsx"
    return path


def _stamp(path: Path) -> tuple[int, int]:
    s = path.stat()
    return s.st_mtime_ns, s.st_size


class App:
    def __init__(self, engine: str | None = None):
        self._engine = engine or _bundled_engine()
        self._files: dict[str, Path] = {}
        self._ask = lambda kind: None  # opens the file window; set by main
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._local: LocalModel | None = None
        self._stopped = False
        self._out: Path | None = None
        self._papers: list[Path] = []
        self._seen: tuple[int, int] | None = None  # the check workbook as the page last saw it
        self._approved = False
        self._reset("files")

    def _reset(self, phase: str) -> None:
        self._phase, self._step = phase, ""
        self._problems: list[str] = []
        self._notes: list[str] = []
        self._outputs: list[str] = []
        self._progress = [0, 0]

    def status(self) -> dict:
        return {
            "phase": self._phase,
            "step": self._step,
            "ready": {"course", "grades"} <= set(self._files) and self._phase != "working",
            "progress": self._progress,
            "approved": self._approved,
            "check": self._checkable() is not None,
            "files": {k: p.name for k, p in self._files.items()}
            | ({"papers": "، ".join(p.name for p in self._papers)} if self._papers else {}),
            "problems": self._problems,
            "notes": self._notes,
            "outputs": self._outputs,
            "folder": self._out.name if self._out else "",
        }

    def pick(self, kind: str) -> dict:
        if kind in KINDS and self._phase != "working":
            chosen = self._ask(kind)
            if chosen and kind == "papers":
                self._papers = [Path(p) for p in chosen]
            elif chosen and kind == "course":
                self._reset("files")
                self._new_course(Path(chosen))
                if self._checkable():
                    self._phase = "review"
                else:
                    self.approve()
            elif chosen:
                self._files[kind] = Path(chosen)
        return self.status()

    def start(self) -> dict:
        with self._lock:
            if self.status()["ready"]:
                self._go(self._work)
        return self.status()

    def _go(self, work) -> None:
        self._reset("working")
        self._stopped = False
        self._thread = threading.Thread(target=work, args=(dict(self._files),))
        self._thread.start()

    def _new_course(self, path: Path) -> None:
        """Marks of another course can have the same item names, so nothing of the last course stays."""
        for kind in ("grades", "drafts", "students"):
            self._files.pop(kind, None)
        self._files["course"], self._seen, self._approved = path, None, False

    # --- Reading the instructor's files, then checking what was read

    def read(self) -> dict:
        with self._lock:
            if "specification" in self._files and self._phase != "working":
                self._approved = False
                self._go(self._read)
        return self.status()

    def _read(self, files: dict[str, Path]) -> None:
        phase = "failed"
        try:
            self._step = "read"
            spec, questions = read_files(files["specification"], self._papers)
            model = None
            if "model" in files and questions and any(c.code for c in spec.clos) and not self._stopped:
                self._step, self._progress = "link", [0, len(questions)]
                try:
                    questions, model = self._link(files["model"], spec, questions), files["model"].name
                except EngineError as e:  # what was read is still useful
                    if not self._stopped:
                        self._notes.append(str(e))
            path = _new_file(files["specification"].parent, "course")
            write_check(path, spec, questions, model)
            self._new_course(path)
            phase = "review"
        except InputError as e:
            self._problems = e.problems
        except Exception as e:
            self._problems.append(f"{type(e).__name__}: {e}")
        finally:
            self._phase = phase

    def _link(self, model: Path, spec, questions):
        def done(n: int) -> None:
            self._progress = [n, len(questions)]

        self._local = LocalModel(model, self._engine)
        try:
            if self._stopped:
                raise EngineError("Stopped.")
            with self._local as local:
                return propose(questions, spec.clos, lambda *a: local.answer(*a, system=LINKING), done)
        finally:
            self._local = None

    def _checkable(self) -> Path | None:
        course = self._files.get("course")
        return course if course and course.suffix.lower() == ".xlsx" else None

    def review(self) -> dict | None:
        """What the check workbook holds now."""
        return self._reviewed("")

    def _reviewed(self, notice: str) -> dict | None:
        path = self._checkable()
        if path is None:
            return None
        try:
            stamp = _stamp(path)
            seen = review.view(path)
        except (InputError, OSError) as e:
            self._problems = e.problems if isinstance(e, InputError) else [f"{path.name}: the file cannot be opened."]
            return None
        self._seen = stamp
        return {**seen, "notice": notice}

    def _edit(self, work, *args) -> dict | None:
        path, notice = self._checkable(), ""
        with self._lock:
            if path is None or self._phase == "working":
                return None
            try:
                if (path.parent / f"~${path.name}").exists():  # Excel has it open, and its next save would undo this one
                    notice = "locked"
                elif self._seen not in (None, _stamp(path)):
                    notice = "changed"  # saved in Excel meanwhile: rows may have moved, so show it first
                else:
                    work(path, *args)
                    self._reset("review")  # an earlier report no longer matches; its files stay in their folder
                if notice != "locked":
                    self._approved = False
            except review.Refused:
                notice = "value"
            except InputError as e:
                self._problems = e.problems
                return None
            except OSError:
                notice = "locked"
            return self._reviewed(notice)

    def change(self, part: str, row: int, field: str, text: str) -> dict | None:
        return self._edit(review.change, part, row, field, text)

    def add(self, part: str, row: int | None = None) -> dict | None:
        return self._edit(review.add, part, row)

    def remove(self, part: str, row: int) -> dict | None:
        return self._edit(review.remove, part, row)

    def confirm(self, rows: list[int]) -> dict | None:
        return self._edit(review.confirm, rows)

    def approve(self) -> dict:
        """Mateen's own checks on the course file. The instructor's yes is already in it."""
        if "course" in self._files and self._phase != "working":
            self._problems, self._approved = [], False
            try:
                load_course(self._files["course"])
                self._approved = True
            except InputError as e:
                self._problems = e.problems
        return self.status()

    def template(self) -> dict:
        """An empty grade file beside the course file, from the class list if one was chosen."""
        if self._approved and self._phase != "working":
            self._problems, self._notes = [], []
            try:
                course = load_course(self._files["course"])
                students, notes = load_roster(self._files["students"], course) if "students" in self._files else ([], [])
                path = _new_file(self._files["course"].parent, "grades")
                write_template(path, course, students)
                self._files["grades"], self._notes = path, list(notes)
            except InputError as e:
                self._problems = e.problems
            except OSError as e:
                self._problems = [f"Could not write the file: {e.strerror}"]
        return self.status()

    def cancel(self) -> dict:
        """Stops the model. A report that is already finished stays."""
        self._stopped = True
        if self._local:
            self._local.stop()
        return self.status()

    def open_file(self, name: str) -> None:
        """One of the files Mateen made, or the course and grade files in use. By name, never by place."""
        if name in self._outputs:
            _open(self._out / name)
        elif name in ("course", "grades") and name in self._files:
            _open(self._files[name])

    def _close(self) -> None:
        self.cancel()
        if self._thread:
            self._thread.join()

    def _work(self, files: dict[str, Path]) -> None:
        phase = "failed"
        try:
            self._step = "report"
            load(files["course"], files["grades"], lambda text: None)  # problems first, then the folder
            self._out = _new_folder(files["grades"].parent)
            made = build(files["course"], files["grades"], self._out, files.get("drafts"), self._notes.append)
            self._outputs = [p.name for p in made]
            phase = "done"
            if "model" in files and not self._stopped:
                self._step = "model"
                self._suggest(files)
        except InputError as e:
            self._problems = e.problems
        except EngineError as e:
            if not self._stopped:
                self._notes.append(str(e))
        except Exception as e:  # nothing else reaches the instructor once the window has no console
            lines = self._notes if self._outputs else self._problems
            lines.append(f"{type(e).__name__}: {e}")
        finally:
            if self._out and not self._outputs and self._out.is_dir() and not any(self._out.iterdir()):
                self._out.rmdir()
            self._phase = phase

    def _suggest(self, files: dict[str, Path]) -> None:
        course, _, results = load(files["course"], files["grades"], lambda text: None)
        self._local = LocalModel(files["model"], self._engine)
        try:
            if self._stopped:  # asked to stop just before the model existed
                return
            with self._local as local:
                rows, dropped = suggest(places(course, results), local.ask)
        finally:
            self._local = None
        write_drafts(self._out / "drafts.xlsx", rows, fingerprint(course, results), files["model"].name)
        self._outputs = [*self._outputs, "drafts.xlsx"]
        if dropped:
            self._notes.append(f"No usable suggestion for: {', '.join(dropped)}.")


def page() -> str:
    text = (HERE / "window.html").read_text(encoding="utf-8")
    for name in ("light", "dark"):
        image = b64encode((HERE / f"mark-{name}.png").read_bytes()).decode()
        text = text.replace(f"{{{{{name}}}}}", f"data:image/png;base64,{image}")
    return text


def main() -> None:
    import webview

    app = App()
    window = webview.create_window(
        "متين", html=page(), js_api=app, width=1200, height=800, min_size=(760, 560),
        maximized=os.name == "nt",  # small or enlarged screens would cut off the stages on the right
    )  # fmt: skip

    def ask(kind: str) -> str | list[str] | None:
        many = kind == "papers"
        chosen = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=many, file_types=KINDS[kind])
        return (list(chosen) if many else chosen[0]) if chosen else None

    app._ask = ask
    test = None
    if "--self-test" in sys.argv:
        from .selftest import run

        test = run
    try:
        webview.start(test, (app, window) if test else None)
    finally:
        app._close()


if __name__ == "__main__":
    main()
