"""Mateen --self-test FOLDER: drives the real window and writes what happened to FOLDER/result.json.

FOLDER holds course.toml, grades.xlsx and model.gguf. With specification.docx and questions.docx beside them, or the same two as .pdf,
the course is read from those and checked in the window, not taken from course.toml. With --hold the model is left running,
so that whoever runs the test can end Mateen by force and see whether the model ends too. With --get only the button that brings
the model is pressed: the real file comes from the internet, is stopped once on the way, and must start. With --update the
instructor allows updates and presses the button: FOLDER/update-test.json says where the test's release is and which key signed it.
With --course a whole Arabic course is done without a model, from its files to the official form and the course file: packaging/course-trial.py
makes FOLDER and compares what came out with the answers.
"""

import json
import re
import sys
import time
import traceback
from pathlib import Path

from openpyxl import load_workbook

from . import update
from .engine import LocalModel
from .sheets import works
from .words import AR_AWAY, AR_STATUSES, HEADS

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
      const e = document.querySelector(`#table [data-key="${key}"]`), at = key.split(',');
      if (e?.onchange) { e.value = value; e.onchange() } else edit('change', at[0], +at[1], at[2], value);  // chosen with buttons, or beside the form
      await chain };
    const tab = name => document.querySelector(`[data-key=tab${name}]`).click();
    const targets = TARGETS, links = LINKS;
    tab('course'); for (const [f, v] of Object.entries(TYPED)) await input('course,0,' + f, v);
    tab('outcomes'); for (const c of D.clos) await input(`clos,${c.row},target`, targets[c.code] || '75%');
    document.getElementById('compared').click(); await chain;
    tab('questions');
    for (const [i, q] of [...D.questions].entries()) {
      const link = links.filter(k => k.assessment === q.assessment && q.text.includes(k.words));
      if (links.length && link.length !== 1) throw `${link.length} answers for question ${q.row}`;
      if (links.length && link[0].marks !== String(q.marks)) throw `question ${q.row}: ${q.marks} marks, not ${link[0].marks}`;
      await edit('change', 'questions', q.row, 'outcome', links.length ? link[0].outcome : D.clos[i % D.clos.length].code) }
    if (links.length && D.questions.length !== links.length) throw `${D.questions.length} questions, not ${links.length}`;
    part = 'ready'; sel = null; draw();
    for (let i = 0; i < 50; i++) {
      const b = document.querySelector('.head .act'); if (!b) break; b.click(); await chain }
    for (const {row} of D.questions.filter(q => !q.checked)) {  // the specification contradicts it: confirmed alone
      const q = D.questions.find(q => q.row === row); look(q); rest_open = true; draw();
      document.querySelector(`#table [data-code="${q.outcome}"]`).click(); document.getElementById('settle').click(); await chain }
    window.leftOver = Object.values(left()).flat();
    tab('sum'); if (!document.getElementById('approve')) throw 'something is left';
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


def _check_script(targets: dict, links: list) -> str:
    said = {"TYPED": TYPED, "TARGETS": targets, "LINKS": links}
    return re.sub("TYPED|TARGETS|LINKS", lambda m: json.dumps(said[m[0]], ensure_ascii=False), CHECK)


def _type_marks(path: Path, items: list[str], marks: dict[str, list]) -> None:
    """In the file that Mateen made, in its own Arabic words, as an instructor would in Excel."""
    book = load_workbook(path)
    ws = book.worksheets[0]
    at = {c.value: c.column for c in ws[1]}
    for row in range(2, ws.max_row + 1):
        if number := ws.cell(row, at[HEADS["student_id"]]).value:
            status, *scores = marks[str(number)]
            ws.cell(row, at[HEADS["status"]]).value = AR_STATUSES[status or "active"]
            for item, score in zip(items, scores, strict=True):
                ws.cell(row, at[item]).value = AR_AWAY.get(score, score)
    book.save(path)


def _course(app, page, folder: Path, result: dict) -> None:
    trial = json.loads((folder / "trial.json").read_text(encoding="utf-8"))
    app._ask = lambda kind: [str(folder / n) for n in trial["files"]] if kind == "files" else str(folder / "form.docx")
    page("document.querySelector('[data-pick=files]').click()")
    _until(lambda: page("!document.getElementById('read').disabled"), "the files were not taken")
    page("document.getElementById('read').click()")
    _until(lambda: page("document.body.dataset.stage") == "check", "the files were not read")
    page(_check_script(trial["targets"], trial["links"]))
    checked = _until(lambda: page("document.body.dataset.checked"), "the check did not end")
    if checked != "work":
        raise RuntimeError(f"not approved: {checked} {page('window.leftOver')} {app.status()['problems']}")
    questions = app.review()["questions"]
    items = [next(q["item"] for q in questions if q["assessment"] == k["assessment"] and k["words"] in q["text"]) for k in trial["links"]]
    _until(lambda: "students" in app.status()["files"], "the class list was not kept")
    page("document.getElementById('template').click()")
    _until(lambda: page("document.getElementById('f-grades').textContent"), "no grade file was made")
    _until(lambda: page("document.getElementById('seenlist').innerText.includes('فاضية')"), "the empty cells were not told")
    _type_marks(app._files["grades"], items, trial["marks"])
    page("dispatchEvent(new Event('focus')); 0")  # back from Excel
    _until(lambda: page("document.getElementById('seenlist').innerText.includes('متوسط')"), "the marks were not told")
    result["seen"] = page("document.getElementById('seenlist').innerText")
    page("document.getElementById('start').click()")
    _until(lambda: page("document.body.dataset.stage") == "end" or app.status()["phase"] == "failed", "the work did not end")
    page("document.getElementById('fillnow').click()")
    _until(lambda: "form" in app.status()["kinds"].values() and page("document.body.dataset.phase") == "done", "the form was not filled")
    result["text"] = page("document.querySelector('main').innerText")
    page("document.getElementById('filego').click()")
    _until(lambda: page("typeof CF !== 'undefined' && !!CF?.mine"), "no course file was made")
    result["course_file"], result["status"] = app.course_file(), app.status()
    page("go('end'); draw(); 0")
    result["ok"] = result["status"]["phase"] == "done"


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
        _until(lambda: page("document.body.dataset.stage") == "home", "the page did not reach Mateen")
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

        if "--course" in sys.argv:
            _course(app, page, folder, result)
            result["seconds"] = round(time.monotonic() - begun, 1)
            save()
            time.sleep(4)  # long enough for a picture of the window
            window.destroy()
            return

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
            page("go('files'); 0")
            page("document.getElementById('read').click()")
            _until(lambda: page("document.body.dataset.stage") == "check", "the files were not read")
            result["read"] = {k: len(v) for k, v in app.review().items() if isinstance(v, list)}
            page(_check_script({}, []))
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
