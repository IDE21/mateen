"""The benchmark of Mateen: the same invented material for every version, marked by the program and not by a person.

    uv run python bench/bench.py run MODEL.gguf RESULT.json [PART ...]     measure the version that is installed
    PYTHONPATH=OTHER/core/src uv run python bench/bench.py run ...         measure another version
    uv run python bench/bench.py show RESULT.json [RESULT.json ...]        put results beside each other

Of all that was asked for, each part counts what is right, what was left to the instructor, and what is wrong.
"""

import contextlib
import dataclasses
import hashlib
import io
import json
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "examples/synthetic-courses")]
import data  # noqa: E402

RESULTS = [
    {"code": "1.1", "text": "Explain core data structures", "actual": "82.0%", "target": "75.0%", "met": True},
    {"code": "1.2", "text": "Describe linked lists and trees", "actual": "61.0%", "target": "70.0%", "met": False},
    {"code": "2.1", "text": "Choose a suitable data structure for a problem", "actual": "55.0%", "target": "75.0%", "met": False},
]


class Score:
    """What came out of one part. misses: each thing that is not right, to be read by a person."""

    def __init__(self):
        self.right = self.left = self.wrong = 0
        self.misses: list[str] = []

    def one(self, name: str, want, got) -> None:
        """got: None when it was left to the instructor."""
        if got == want:
            self.right += 1
        else:
            self.left += got is None
            self.wrong += got is not None
            self.misses.append(f"{name}: want {want}, got {got}")

    def many(self, name: str, want: list, got: list) -> None:
        """A value that is not there is left; one that should not be there is wrong, and stands for one that is missing."""
        w, g = Counter(want), Counter(got)
        missing, extra = list((w - g).elements()), list((g - w).elements())
        self.right += (w & g).total()
        self.wrong += len(extra)
        self.left += max(0, len(missing) - len(extra))
        if missing or extra:
            self.misses.append(f"{name}: missing {missing}, extra {extra}")


# --- Parts without the model


def figures(_) -> Score:
    """Each figure of four reports, against a second calculation."""
    import run

    s = Score()
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as said:
        total = run.main(None, Path(t))
    s.right, s.wrong = total["figures right"], total["figures"] - total["figures right"]
    s.misses = [line.strip() for line in said.getvalue().splitlines() if "WRONG figure" in line]
    return s


def bubbles(_) -> Score:
    """120 sheets, drawn and then turned, blurred, darkened on one side and marked with a light or a dark pencil."""
    from PIL import Image, ImageDraw, ImageFilter

    from mateen.bubbles import ROUND, Form, NoSheet, draw, read

    s, r = Score(), random.Random(2026)
    for n in range(120):
        form = Form(r.choice((10, 20, 40, 60)), r.choice((2, 4, 5)), r.choice((7, 9, 10)), r.choice(("ar", "en")))
        number = "".join(r.choice("0123456789") for _ in range(form.digits))
        answers = [r.randrange(form.options) for _ in range(form.questions)]
        page, dots = draw(form, 8), 8
        pen, size = ImageDraw.Draw(page), ROUND / 2 * dots
        for x, y in [line[int(d)] for line, d in zip(form.number, number, strict=True)] + [line[a] for line, a in zip(form.answers, answers, strict=True)]:
            x, y, k = x * dots + r.uniform(-4, 4), y * dots + r.uniform(-4, 4), size * r.uniform(0.7, 1)
            pen.ellipse([x - k, y - k, x + k, y + k], fill=r.randrange(30, 150))
        desk = Image.new("L", (int(page.width * 1.3), int(page.height * 1.3)), r.randrange(40, 110))
        desk.paste(page, (int(page.width * 0.15), int(page.height * 0.15)))
        shade = Image.linear_gradient("L").rotate(r.choice((0, 90, 180, 270))).resize(desk.size).point(lambda v, low=r.uniform(0.55, 1): int(255 * (low + (1 - low) * v / 255)))
        desk = Image.composite(desk, Image.new("L", desk.size, 0), shade)
        desk = desk.rotate(r.choice((0, 0, 90, 180)) + r.uniform(-9, 9), Image.BICUBIC, expand=True, fillcolor=60).filter(ImageFilter.GaussianBlur(r.uniform(0.5, 3)))
        try:
            got = read(desk)
            seen, ident = (got.answers if got.form == form else [None] * len(answers)), got.number
        except NoSheet:
            seen, ident = [None] * len(answers), None
        for k, (a, b) in enumerate(zip(answers, seen, strict=True), 1):
            s.one(f"sheet {n}, answer {k}", a, b if isinstance(b, int) else None)
        s.one(f"sheet {n}, number", number, ident if ident and ident.isdigit() else None)
    return s


def _files(folder: Path) -> None:
    """Each specification as Word and Excel, each paper as Word, and all of them as PDF."""
    from docx import Document
    from docx.oxml import OxmlElement
    from openpyxl import Workbook

    def rtl(p) -> None:
        p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        for run in p.runs:
            run._r.get_or_add_rPr().append(OxmlElement("w:rtl"))

    def word(path: Path, blocks: list) -> None:
        d, ar = Document(), blocks[0] == "ar"
        for b in blocks[1:]:
            if b[0] == "t" and not isinstance(b, str):
                t = d.add_table(len(b[1]), max(map(len, b[1])), style="Table Grid")
                if ar:
                    t._tbl.tblPr.append(OxmlElement("w:bidiVisual"))
                for row, texts in zip(t.rows, b[1], strict=True):
                    for cell, text in zip(row.cells, texts, strict=False):
                        cell.text = text
                        if ar:
                            rtl(cell.paragraphs[0])
                d.add_paragraph("")
                continue
            p = d.add_paragraph(b) if isinstance(b, str) else d.add_heading(b[1], 1) if b[0] == "h" else d.add_paragraph(b[1], style="List Number" if b[0] == "n" else "List Bullet")
            if ar:
                rtl(p)
        d.save(path)

    for name, (blocks, _) in data.PLANS.items():
        word(folder / f"{name}.docx", blocks)
        wb = Workbook()
        for b in blocks[1:]:
            for row in [[b]] if isinstance(b, str) else b[1] if b[0] == "t" else [[b[1]]]:
                wb.active.append([int(x) if x.isascii() and x.isdigit() and len(x) < 9 else x for x in row])
            wb.active.append([])
        wb.save(folder / f"{name}.xlsx")
    for name, (blocks, *_) in data.PAPERS.items():
        word(folder / f"{name}.docx", blocks)
    subprocess.run([shutil.which("soffice") or "soffice", "--headless", "--convert-to", "pdf", "--outdir", str(folder), *map(str, folder.glob("*.docx"))], capture_output=True, check=True)


def reading(_) -> Score:
    """The name, code, outcomes, assessments and topics of eight specifications in three formats, and the questions of four papers in two."""
    from mateen.intake import read_questions, read_specification
    from mateen.model import InputError

    s, letters = Score(), str.maketrans("أابجد", "aabcd")
    with tempfile.TemporaryDirectory() as t:
        folder = Path(t)
        _files(folder)
        for name, (_, want) in data.PLANS.items():
            for end in ("docx", "xlsx", "pdf"):
                try:
                    got = read_specification(folder / f"{name}.{end}")
                except InputError:
                    got = None
                course = {k: v.value for k, v in got.course.items()} if got else {}
                for k in ("title", "code"):
                    s.one(f"{name}.{end} {k}", want[k].replace(" ", ""), (course.get(k) or "").replace(" ", "") or None)
                s.many(f"{name}.{end} outcomes", want["clos"], [(c.code, c.text) for c in got.clos] if got else [])
                s.many(f"{name}.{end} assessments", [(n, Fraction(w)) for n, w in want["assess"]], [(a.name, Fraction(str(a.weight))) for a in got.assessments if a.weight not in (None, "")] if got else [])
                s.many(f"{name}.{end} topics", want["topics"], [x.text for x in got.topics] if got else [])
        for name, (blocks, assessment, want) in data.PAPERS.items():
            for end in ("docx", "pdf"):
                try:
                    got = read_questions(folder / f"{name}.{end}", data.PAPER_NAMES[blocks[0]], ["1.1", "2.1"])
                except InputError:
                    got = []
                s.many(f"{name}.{end}", [*((n, str(m)) for n, m in want), assessment], [(re.sub(r"^\D+", "", q.label).lower().translate(letters), str(q.marks)) for q in got] + sorted({q.assessment for q in got}))
    return s


# --- Parts with the model


def linking(model: Path) -> Score:
    """48 questions of five courses: which outcome each one measures."""
    from mateen.engine import LocalModel
    from mateen.intake import FoundClo, Question
    from mateen.propose import propose

    s, empty = Score(), dict.fromkeys((f.name for f in dataclasses.fields(FoundClo)), "")
    with LocalModel(model) as local:
        for course, (outcomes, rows) in data.LINK.items():
            clos = [FoundClo(**{**empty, "code": c, "text": x}) for c, x in outcomes.items()]
            got = propose([Question("", "", None, q, "exam, 1") for q, _ in rows], clos, local.link)
            for (q, want), g in zip(rows, got, strict=True):
                s.one(f"{course}: {q[:70]}", want, g.outcome or None)
    return s


def conversation(model: Path) -> Score:
    """60 messages: is the reply about what was asked, and is work of another kind refused?"""
    from mateen import chat
    from mateen.cards import CARDS
    from mateen.engine import LocalModel

    def about(reply: str) -> str | None:
        for name, card in CARDS.items():
            if reply in card[1:]:
                return name
        for texts, name in (("OTHER", "something_else"), ("CANNOT", "making_or_marking_exams"), ("UNSURE", None), ("NAME", "name"), ("MAKER", "name"), ("DOES", "steps"), ("HELLO", "greeting"), ("THANKS", "greeting")):
            if reply in getattr(chat, texts, {}).values():
                return name
        ideas = "•" in reply or any(reply.endswith(x) for x in getattr(chat, "FROM_MODEL", {}).values())
        return "ideas_to_improve" if ideas else "course_results" if any(w in reply for w in chat.WHY.values()) else reply[:60]

    s = Score()
    with LocalModel(model) as local:
        for line in data.CHAT.strip().splitlines():
            want, text = line.split("|", 1)
            s.one(text, want, about(chat.talk(text, RESULTS, local)))
    return s


def marking(model: Path) -> Score:
    """72 points of 24 answers, in code, explanation and calculation: was the point earned?"""
    from mateen import marking as m
    from mateen.engine import LocalModel

    s, marker = Score(), m.Marker("llama-server", None)
    with LocalModel(model) as local:
        for item in data.MARK:
            marker.key = m.Key(item["question"], item["key"], tuple((p, Fraction(1)) for p in item["points"]), "")
            for n, (answer, earned) in enumerate(item["answers"], 1):
                marker._mark(local, 0, answer)
                for p, want, (got, _) in zip(item["points"], earned, marker._marked[0].judged, strict=True):
                    s.one(f"{item['name']} {n}: {p}", bool(want), got)
    return s


def questions(model: Path) -> Score:
    """42 questions asked for from two lectures. Counted as right here: offered at all. Whether they are good is for a person to say."""
    from mateen import questions as q

    outlined = getattr(q, "outlined", list)  # up to 0.3.0 the slides were used as they are

    s = Score()
    for name, slides in data.LECTURES.items():
        exam = q.Exam("llama-server")
        exam.files = [(f"{name}.pptx", outlined([(f"{name}.pptx, slide {n}", t) for n, t in enumerate(slides, 1)]))]
        if why := exam.write(model, {"choice": 6, "judge": 6, "essay": 2, "case": 3, "compare": 2, "problem": 2}):
            raise SystemExit(f"questions: {why}")
        exam._thread.join()
        s.right += len(exam.items)
        s.left += 21 - len(exam.items)
        s.misses += [json.dumps(i, ensure_ascii=False) for i in exam.status()["items"]]  # to be read by a person
    return s


PARTS = {f.__name__: f for f in (figures, bubbles, reading, linking, conversation, marking, questions)}


def measure(model: Path, out: Path, only: list[str]) -> None:
    import mateen

    print(f"Mateen from {Path(mateen.__file__).parent}", flush=True)  # said, and not kept: the place is of this computer
    got = {"material": hashlib.sha256((HERE / "data.py").read_bytes()).hexdigest()[:12], "computer": f"{platform.system()} {platform.machine()}", "parts": {}}
    if out.exists() and only:  # some parts again: the others stay
        old = json.loads(out.read_text(encoding="utf-8"))
        if old["material"] == got["material"]:
            got["parts"] = old["parts"]
    for name in only or PARTS:
        began = time.time()
        s = PARTS[name](model)
        got["parts"][name] = {"right": s.right, "left": s.left, "wrong": s.wrong, "seconds": round(time.time() - began, 1), "misses": s.misses}
        out.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name:13} right {s.right:5} left {s.left:4} wrong {s.wrong:4}  {time.time() - began:6.1f} s", flush=True)


def show(files: list[Path]) -> None:
    runs = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    if len({r["material"] for r in runs}) > 1:
        raise SystemExit("These results come from different material and cannot be compared.")
    print("| Part | " + " | ".join(f.stem for f in files) + " |\n|---|" + "---|" * len(files))
    for name in PARTS:
        if all(name in r["parts"] for r in runs):
            print(f"| {name} | " + " | ".join(f"{100 * p['right'] / (p['right'] + p['left'] + p['wrong']):.1f}% right, {p['left']} left, {p['wrong']} wrong, {p['seconds']:.0f} s" for p in (r["parts"][name] for r in runs)) + " |")


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"] and len(sys.argv) > 3:
        measure(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
    elif sys.argv[1:2] == ["show"] and len(sys.argv) > 2:
        show([Path(a) for a in sys.argv[2:]])
    else:
        raise SystemExit(__doc__)
