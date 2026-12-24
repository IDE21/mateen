"""Ask the local model to do what Mateen cannot do yet: read the specification and the questions, and link
each question to an outcome. Then build the course file from its answers alone and compare every figure.

Run from core/: uv run python ../examples/golden-course/ask_model.py MODEL.gguf OUT_FOLDER
"""

import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from design import ASSESSMENTS, CLOS, COURSE, ITEMS, THRESHOLD, THRESHOLD_SOURCE
from docx import Document
from docx.table import Table

from mateen.cli import load
from mateen.engine import IDENTITY, LocalModel

HERE = Path(__file__).parent
ROUNDS = 5
NONE = "none"
SYSTEM = IDENTITY + "Copy facts exactly as written in the document. Do not add, correct or leave out anything."
# Questions that belong to no outcome of this course, and questions where a careful reader could choose either.
OUTSIDE = [
    "Compute the derivative of x squared times sine x.",
    "Explain how a router chooses the path of a packet.",
    "List the causes of the First World War.",
    "Draw the free-body diagram of a block on a slope.",
]
EITHER = [
    ("Normalize the table below to third normal form and draw the resulting relational schema.", ("1.2", "2.1")),
    ("Rewrite the SQL query below so that it can use the index on order_date.", ("2.2", "2.3")),
]


# A second course, to check that a way of asking was not merely fitted to the golden questions.
OTHER_CLOS = {
    "1.1": "Describe the main data structures, how they are built and where they fit",
    "1.2": "Compare data structures by their advantages and limits",
    "2.1": "Select a data structure that suits a given problem",
    "2.2": "Implement sorting, searching, insertion and deletion algorithms in Java",
    "3.1": "Work independently to improve programming solutions",
    "3.2": "Cooperate with a team to solve a programming problem",
}
OTHER = [
    ("Describe how a circular queue is stored in an array.", "1.1"),
    ("Explain the parts of a binary search tree node and how nodes are linked.", "1.1"),
    ("Give two advantages and two limits of a linked list compared with an array.", "1.2"),
    ("Compare a hash table with a balanced tree in speed and memory.", "1.2"),
    ("A print server must serve jobs in arrival order. Choose a data structure and justify your choice.", "2.1"),
    ("A text editor needs an undo command. Which data structure would you use, and why?", "2.1"),
    ("Write a Java method that inserts a value into a sorted linked list.", "2.2"),
    ("Write a Java method for binary search in a sorted array.", "2.2"),
    ("Implement quicksort in Java for an array of integers.", "2.2"),
    ("Individual task: without help, improve the running time of your own earlier solution and submit it.", "3.1"),
    ("Group task: agree on roles, share the code and solve the maze problem together.", "3.2"),
    ("Team record: marked on each member's share of the work and on meetings held.", "3.2"),
]
WAYS = ("with none", "must choose", "reason first")


def obj(**fields) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def many(**fields) -> dict:
    return obj(rows={"type": "array", "items": obj(**fields)})


TEXT, NUMBER = {"type": "string"}, {"type": "number"}


def text_of(path: Path) -> str:
    lines = []
    for part in Document(path).iter_inner_content():
        if isinstance(part, Table):
            lines += [" | ".join(c.text for c in r.cells) for r in part.rows]
        elif part.text.strip():
            lines.append(part.text)
    return "\n".join(lines)


def ask(local: LocalModel, prompt: str, schema: dict, seed: int):
    body = {
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "temperature": 0.2, "seed": seed, "max_tokens": 1500,
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
    }  # fmt: skip
    try:
        return json.loads(json.loads(local._send("/v1/chat/completions", body))["choices"][0]["message"]["content"])
    except ValueError:
        return None


def read_files(local: LocalModel, seed: int) -> dict:
    spec = "Document:\n" + text_of(HERE / "specification.docx") + "\n\nTask: "
    paper = "Document:\n" + text_of(HERE / "questions.docx") + "\n\nTask: "
    names = ("title", "code", "program", "department", "college", "institution")
    return {
        "course": ask(local, spec + "give the identity of the course.", obj(**dict.fromkeys(names, TEXT)), seed),
        "clos": ask(local, spec + "list every course learning outcome, with its domain and the code of its aligned PLO.",
                    many(code=TEXT, domain={"enum": ["knowledge", "skills", "values"]}, text=TEXT, plo=TEXT), seed),
        "assessments": ask(local, spec + "list every assessment activity with its percentage of the total score.",
                           many(name=TEXT, percent=NUMBER), seed),
        "items": ask(local, paper + "list every item with the name of its assessment and its marks.",
                     many(item=TEXT, assessment=TEXT, marks=NUMBER), seed),
    }  # fmt: skip


def link(local: LocalModel, question: str, seed: int, way: str, texts: dict) -> str:
    codes = list(texts)
    random.Random(seed).shuffle(codes)  # the position in the list must not decide
    outcomes = "\n".join(f"{c}: {texts[c]}" for c in codes)
    prompt = f"Course learning outcomes:\n{outcomes}\n\nQuestion:\n{question}\n\nWhich one outcome does this question measure?"
    choice = {"enum": codes if way == "must choose" else [*codes, NONE]}
    if way == "must choose":
        prompt += " Choose the closest one."
    else:
        prompt += f' Answer "{NONE}" if it measures none of them.'
    if way == "reason first":
        prompt += " First say in one short sentence what the student has to do."
        answer = ask(local, prompt, obj(student_does=TEXT, outcome=choice), seed)
    else:
        answer = ask(local, prompt, obj(outcome=choice), seed)
    return answer["outcome"] if answer else "unreadable"


WANT = {
    "course": {k: COURSE[k] for k in ("title", "code", "program", "department", "college", "institution")},
    "clos": {"rows": [{"code": c, "domain": v[0], "text": v[1], "plo": v[2]} for c, v in CLOS.items()]},
    "assessments": {"rows": [{"name": n, "percent": w} for n, w, _ in ASSESSMENTS.values()]},
    "items": {"rows": [{"item": i, "assessment": ASSESSMENTS[v[0]][0], "marks": v[1]} for i, v in ITEMS.items()]},
}


KEY = {"clos": "code", "assessments": "name", "items": "item"}


def cells(name: str, part) -> set:
    """Every fact as (row, field, value). Rows are matched by code or name, not by position."""
    rows = part.get("rows", [part]) if isinstance(part, dict) else []
    return {(r.get(KEY.get(name)), k, v) for r in rows for k, v in r.items()}


def drop_headings(got: dict) -> None:
    """Code, not the model: in the national form, codes that end in .0 are the titles of the domains."""
    if got["clos"]:
        got["clos"]["rows"] = [c for c in got["clos"]["rows"] if not c["code"].endswith(".0")]


def course_file(got: dict, links: dict) -> str:
    """course.toml from the model's answers. Only the targets and the limit come from the coordinator."""
    q = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731
    out = ["[course]", *(f"{k} = {q(got['course'].get(k, v))}" for k, v in COURSE.items())]
    out += ["[policy]", f"mastery_threshold = {THRESHOLD}", f"source = {q(THRESHOLD_SOURCE)}"]
    ids = {name: key for key, (name, *_) in ASSESSMENTS.items()}
    for a in got["assessments"]["rows"]:
        out += ["[[assessments]]", f"id = {q(ids.get(a['name'], a['name']))}", f"name = {q(a['name'])}", f"weight = {a['percent']}"]
    for c in got["clos"]["rows"]:
        out += ["[[clos]]", *(f"{k} = {q(v)}" for k, v in c.items()), f"target = 0.{CLOS[c['code']][3] if c['code'] in CLOS else 75}"]
    for i in got["items"]["rows"]:
        a = i["assessment"].split(":")[0]
        out += ["[[items]]", f"id = {q(i['item'])}", f"assessment = {q(ids.get(a, a))}", f"max = {i['marks']}", f"clo = {q(links[i['item']])}"]
    return "\n".join(out) + "\n"


def score(links: dict, want: dict) -> str:
    each = [c == want[q] for q, codes in links.items() for c in codes]
    most = [Counter(codes).most_common(1)[0][0] == want[q] for q, codes in links.items()]
    return f"{sum(each)}/{len(each)} answers, {sum(most)}/{len(most)} questions by majority"


def main() -> None:
    model, folder = Path(sys.argv[1]), Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    texts = {c: v[1] for c, v in CLOS.items()}
    reading, links = [], {w: {k: {} for k in ("golden", "other", "outside", "either")} for w in WAYS}
    begin, seeds = time.monotonic(), range(1, ROUNDS + 1)
    with LocalModel(model) as local:
        for seed in seeds:
            reading.append(read_files(local, seed))
        print(f"reading: {time.monotonic() - begin:.0f} s", flush=True)
        for way in WAYS:
            start = time.monotonic()
            sets = {
                "golden": {i: (v[4], texts) for i, v in ITEMS.items()}, "other": {q: (q, OTHER_CLOS) for q, _ in OTHER},
                "outside": {q: (q, texts) for q in OUTSIDE}, "either": {q: (q, texts) for q, _ in EITHER},
            }  # fmt: skip
            for name, group in sets.items():
                for key, (q, outcomes) in group.items():
                    links[way][name][key] = [link(local, q, s, way, outcomes) for s in seeds]
            print(f"{way}: {time.monotonic() - start:.0f} s", flush=True)
    (folder / "model.json").write_text(json.dumps({"model": model.name, "reading": reading, "links": links}, ensure_ascii=False, indent=1), encoding="utf-8")

    for part in WANT:
        want = cells(part, WANT[part])
        found = [cells(part, r[part]) for r in reading]
        extra = Counter(x[0] for f in found for x in f - want if x[1] == KEY.get(part))
        print(f"read {part}: {sum(len(want & f) for f in found)}/{len(want) * ROUNDS} facts; rows that should not be there: {dict(extra)}")
        for x in {x for f in found for x in f - want if x[0] not in extra}:
            print("   wrong:", x)
    want = {i: v[2] for i, v in ITEMS.items()}
    answers = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))["achieved"]
    truth = {c: [v["achieved"], v["counted"]] for c, v in answers.items()}
    for way in WAYS:
        got = links[way]
        print(f"\n[{way}] golden: {score(got['golden'], want)}; other course: {score(got['other'], dict(OTHER))}")
        for name, key in (("golden", want), ("other", dict(OTHER))):
            for q, codes in got[name].items():
                if set(codes) != {key[q]}:
                    print("  ", q[:70], "| want", key[q], "| got", dict(Counter(codes)))
        print("   outside:", [dict(Counter(c)) for c in got["outside"].values()], "either:", [dict(Counter(c)) for c in got["either"].values()])
        most = {i: Counter(codes).most_common(1)[0][0] for i, codes in got["golden"].items()}
        for name, tidy in (("model alone", False), ("with the .0 rule in code", True)):
            facts = json.loads(json.dumps(reading[0]))
            if tidy:
                drop_headings(facts)
            path = folder / f"course-{way.replace(' ', '-')}-{'tidy' if tidy else 'raw'}.toml"
            try:
                path.write_text(course_file(facts, most), encoding="utf-8")
                figures = {r.clo.code: [r.achieved, r.counted] for r in load(path, HERE / "grades.xlsx")[2].clos}
                bad = {c: f for c, f in figures.items() if truth[c] != f}
                print(f"   {name}: {6 - len(bad)}/6 outcomes equal to the answers", bad or "")
            except Exception as e:
                print(f"   {name}: no course file ({type(e).__name__}: {str(e)[:160]})")


if __name__ == "__main__":
    main()
