"""Mateen --self-test FOLDER: drives the real window and writes what happened to FOLDER/result.json.

FOLDER holds course.toml, grades.xlsx and model.gguf. With --hold the model is left running,
so that whoever runs the test can end Mateen by force and see whether the model ends too.
"""

import json
import sys
import time
import traceback
from pathlib import Path

LIMIT = 240
SOURCES = {"course": "course.toml", "grades": "grades.xlsx", "model": "model.gguf"}


def _until(test, what: str):
    end = time.monotonic() + LIMIT
    while time.monotonic() < end:
        value = test()
        if value:
            return value
        time.sleep(0.02)
    raise TimeoutError(what)


def run(app, window) -> None:
    folder = Path(sys.argv[sys.argv.index("--self-test") + 1]).resolve()
    result: dict = {"ok": False}

    def page(script: str):
        return window.evaluate_js(script)

    def save() -> None:
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    def model_pid():
        local = app._local
        return local and local.process and local.process.pid

    try:
        app._ask = lambda kind: str(folder / SOURCES[kind])
        _until(lambda: page("document.body.dataset.phase") == "files", "the page did not reach Mateen")
        result["browser"] = page("navigator.userAgent")
        result["start_closed_at_first"] = page("document.getElementById('start').disabled")
        for kind in SOURCES:
            page(f"document.querySelector('[data-pick={kind}]').click()")
            name = SOURCES[kind]
            _until(lambda n=name, k=kind: page(f"document.getElementById('f-{k}').textContent") == n, f"{kind} not shown")
        started = time.monotonic()
        page("document.getElementById('start').click()")
        result["model_pid"] = _until(model_pid, "the model did not start")
        if "--hold" in sys.argv:
            app._local.stop = lambda: None
            result["ok"] = True
            save()
            time.sleep(LIMIT)
        _until(lambda: page("document.body.dataset.phase") in ("done", "failed"), "the work did not end")
        result["seconds"] = round(time.monotonic() - started, 1)
        result["status"] = app.status()
        result["text"] = page("document.querySelector('main').innerText")
        result["ok"] = result["status"]["phase"] == "done"
        save()
        time.sleep(4)  # long enough for a picture of the window
        # Close the window in the middle of the next run: the model must not outlive it.
        page("document.getElementById('start').click()")
        result["second_model_pid"] = _until(model_pid, "the model did not start again")
    except Exception:
        result["ok"], result["error"] = False, traceback.format_exc()
    save()
    window.destroy()
