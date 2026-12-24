"""Mateen in a window: choose the files, make the report, open it.

A trial of the desktop app: one report, with or without the model on this computer.
The page can call the five public methods of App and nothing else. It is given file names, never places.
"""

import os
import subprocess
import sys
import threading
from base64 import b64encode
from pathlib import Path

from .cli import build, load
from .drafts import fingerprint, places, suggest, write_drafts
from .engine import EngineError, LocalModel
from .model import InputError

HERE = Path(__file__).parent
KINDS = {  # what the page may ask for, and the file types offered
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
        self._reset("files")

    def _reset(self, phase: str) -> None:
        self._phase, self._step = phase, ""
        self._problems: list[str] = []
        self._notes: list[str] = []
        self._outputs: list[str] = []

    def status(self) -> dict:
        return {
            "phase": self._phase,
            "step": self._step,
            "ready": {"course", "grades"} <= set(self._files) and self._phase != "working",
            "files": {k: p.name for k, p in self._files.items()},
            "problems": self._problems,
            "notes": self._notes,
            "outputs": self._outputs,
            "folder": self._out.name if self._out else "",
        }

    def pick(self, kind: str) -> dict:
        if kind in KINDS and self._phase != "working":
            chosen = self._ask(kind)
            if chosen:
                self._files[kind] = Path(chosen)
        return self.status()

    def start(self) -> dict:
        with self._lock:
            if self.status()["ready"]:
                self._reset("working")
                self._stopped = False
                self._thread = threading.Thread(target=self._work, args=(dict(self._files),))
                self._thread.start()
        return self.status()

    def cancel(self) -> dict:
        """Stops the model. A report that is already finished stays."""
        self._stopped = True
        if self._local:
            self._local.stop()
        return self.status()

    def open_file(self, name: str) -> None:
        if name in self._outputs:
            _open(self._out / name)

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
    window = webview.create_window("متين", html=page(), js_api=app, width=900, height=760, min_size=(620, 520))

    def ask(kind: str) -> str | None:
        chosen = window.create_file_dialog(webview.FileDialog.OPEN, file_types=KINDS[kind])
        return chosen[0] if chosen else None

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
