"""Mateen --self-test FOLDER: drives the real window and writes what happened to FOLDER/result.json.

FOLDER holds course.toml, grades.xlsx and model.gguf. With specification.docx and questions.docx beside them, or the same two as .pdf,
the course is read from those and checked in the window, not taken from course.toml. With --hold the model is left running,
so that whoever runs the test can end Mateen by force and see whether the model ends too. With --get only the button that brings
the model is pressed: the real file comes from the internet, is stopped once on the way, and must start. With --update the
instructor allows updates and presses the button: FOLDER/update-test.json says where the test's release is and which key signed it.
"""

import json
import sys
import time
import traceback
from pathlib import Path

from . import update
from .engine import LocalModel
from .sheets import works

LIMIT = 240
GET_LIMIT = 900
SOURCES = {"course": "course.toml", "grades": "grades.xlsx", "model": "model.gguf"}
WORD = {"specification": "specification.docx", "papers": "questions.docx", "model": "model.gguf"}
# What an instructor would type. The links are only spread over the outcomes: this tests the window, not the model.
TYPED = {
    "program": "Example Program", "department": "Example Department", "college": "Example College",
    "institution": "Example University", "academic_year": "2026-2027", "semester": "First", "instructor": "Example",
    "coordinator": "Example", "section": "01", "mastery_threshold": "80%", "source": "Self-test",
}  # fmt: skip
CHECK = """(async () => {
  try {
    const input = async (key, value) => {
      const e = document.querySelector(`[data-key="${key}"]`); e.value = value; e.onchange(); await chain };
    const tab = name => document.querySelector(`[data-key=tab${name}]`).click();
    tab('course'); for (const [f, v] of Object.entries(TYPED)) await input('course,0,' + f, v);
    tab('clos'); for (const c of D.clos) await input(`clos,${c.row},target`, '75%');
    tab('assessments'); document.getElementById('compared').click(); await chain;
    tab('questions');
    for (const [i, q] of [...D.questions].entries())
      await edit('change', 'questions', q.row, 'outcome', D.clos[i % D.clos.length].code);
    for (let i = 0; i < 50; i++) {
      const b = document.querySelector('.head .act'); if (!b) break; b.click(); await chain }
    for (const {row} of D.questions.filter(q => !q.checked)) {  // the specification contradicts it: confirmed alone
      look(D.questions.find(q => q.row === row)); document.querySelector('#acts .go').click(); await chain }
    window.leftOver = Object.values(left()).flat();
    document.getElementById('approve').click(); await chain;
    document.body.dataset.checked = stage;
  } catch (e) { document.body.dataset.checked = 'failed: ' + e }
})(); 0"""


def _until(test, what: str, limit: float = LIMIT):
    end = time.monotonic() + limit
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

    begun = time.monotonic()
    try:
        kind = next((k for k in (".docx", ".pdf") if (folder / f"specification{k}").is_file()), "")
        word = kind and "--hold" not in sys.argv
        chosen = {**WORD, "specification": f"specification{kind}", "papers": f"questions{kind}"}
        sources = {**chosen, "grades": SOURCES["grades"]} if word else SOURCES
        app._ask = lambda kind: [str(folder / sources[kind])] if kind == "papers" else str(folder / sources[kind])
        _until(lambda: page("document.body.dataset.phase") == "files", "the page did not reach Mateen")
        result["ready_at"] = time.time()  # whoever started Mateen knows when that was
        result["browser"] = page("navigator.userAgent")
        result["start_closed_at_first"] = page("document.getElementById('start').disabled")

        if "--update" in sys.argv:
            release = json.loads((folder / "update-test.json").read_text(encoding="utf-8"))
            result["asked_at_first"] = app.status()["update"]["ask"]  # this Mateen knows no key yet, or was not asked yet
            update.FEED, update.KEY = release["feed"], release["key"]
            page("(async()=>{S=await api().status();draw()})(); 0")
            _until(lambda: page("!document.getElementById('news').hidden"), "permission was not asked")
            result["question"] = page("document.getElementById('news').innerText")
            page("document.getElementById('newsyes').click()")
            _until(lambda: page("document.getElementById('newsyes').textContent") == "حدّث", "the update was not told")
            result["news"], result["ok"] = page("document.getElementById('news').innerText"), True
            save()
            page("document.getElementById('newsyes').click()")
            _until(lambda: app._update_file or app._update_trouble, "the update did not come")
            result["trouble"], result["ok"] = app._update_trouble, not app._update_trouble
            save()
            return  # Mateen closes by itself, and the installer goes on

        if "--get" in sys.argv:
            result["model_at_first"] = page("document.getElementById('f-model').textContent")
            if not result["model_at_first"]:
                page("document.getElementById('get').click()")
                _until(lambda: app.status()["getting"]["done"] > 50_000_000, "nothing came")
                page("document.getElementById('getstop').click()")
                _until(lambda: page("!document.getElementById('get').hidden"), "it did not stop")
                result["kept"], result["button"] = app._fetch.done, page("document.getElementById('get').textContent")
                page("document.getElementById('get').click()")
                _until(lambda: app.status()["getting"]["trouble"] or page("document.getElementById('f-model').textContent"), "the model did not come", GET_LIMIT)
            result["status"] = app.status()
            with LocalModel(app._files["model"], app._engine) as local:
                result["model_pid"] = local.process.pid
            result["seconds"], result["ok"] = round(time.monotonic() - begun, 1), True
            save()
            window.destroy()
            return

        def pick(kinds) -> None:
            for kind in kinds:
                page(f"document.querySelector('[data-pick={kind}]').click()")
                _until(lambda k=kind: page(f"document.getElementById('f-{k}').textContent") == sources[k], f"{kind} not shown")

        if word:
            pick(WORD)
            page("document.getElementById('read').click()")
            _until(lambda: page("document.body.dataset.stage") == "check", "the files were not read")
            result["read"] = {k: len(v) for k, v in app.review().items() if isinstance(v, list)}
            page(CHECK.replace("TYPED", json.dumps(TYPED)))
            checked = _until(lambda: page("document.body.dataset.checked"), "the check did not end")
            if checked != "work":
                raise RuntimeError(f"not approved: {checked} {page('window.leftOver')} {app.status()['problems']}")
            pick(["grades"])
        else:
            pick(SOURCES)
        started = time.monotonic()
        page("document.getElementById('start').click()")
        result["model_pid"] = _until(model_pid, "the model did not start")
        if "--hold" in sys.argv:
            # Mateen ends the model itself when the work is done, and a tiny model is done within a second.
            app._local.process.terminate = app._local.process.kill = lambda: None
            result["ok"] = True
            save()
            time.sleep(LIMIT)
        _until(lambda: page("document.body.dataset.phase") in ("done", "failed"), "the work did not end")
        result["seconds"] = round(time.monotonic() - started, 1)
        result["status"] = app.status()
        result["text"] = page("document.querySelector('main').innerText")
        result["bubbles"] = works()
        result["ok"] = result["status"]["phase"] == "done" and result["bubbles"]
        save()
        time.sleep(4)  # long enough for a picture of the window
        # Close the window in the middle of the next run: the model must not outlive it.
        page("document.getElementById('start').click()")
        result["second_model_pid"] = _until(model_pid, "the model did not start again")
    except Exception:
        result["ok"], result["error"], result["getting"] = False, traceback.format_exc(), app.status()["getting"]
    result["closing_at"] = time.time()
    save()
    window.destroy()
