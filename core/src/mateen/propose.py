"""Ask the model which outcome each question measures. It proposes; the instructor decides."""

import random
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from .intake import FoundClo, Question

TRIES = 5  # side by side
LONGEST = 3000  # characters of one question shown to the model


ASK = "Which one outcome does this question measure? Choose the closest one."
BELONGS = "Is this question about the subject of this course? Answer yes, or no when it comes from another field."


def _one_of(name: str, values: list[str]) -> dict:
    return {"type": "object", "properties": {name: {"enum": values}}, "required": [name], "additionalProperties": False}


def _paper(q: Question) -> str:
    return re.split(r", (?:paragraph|table) \d+", q.source)[0]


def propose(
    questions: list[Question], clos: list[FoundClo], ask: Callable[[str, str, dict, int], dict | None],
    done: Callable[[int], None] = lambda n: None,
) -> list[Question]:  # fmt: skip
    """Ask five times with the outcomes in another order. Only five equal answers fill the outcome.

    When asked directly the model is always sure; where it only guesses, its answers differ from try to try.
    It can still send a question from another course to one outcome every time, so that is asked separately
    and settled for the whole paper: one doubtful question keeps its outcome and gets a warning.
    """
    texts = {c.code: c.text for c in clos if c.code}
    asked = [n for n, q in enumerate(questions) if texts and not q.codes]
    answers: dict[int, list] = {n: [] for n in asked}
    belongs: dict[int, bool] = {}
    ready, lock, failed = len(questions) - len(asked), threading.Lock(), threading.Event()

    def one_try(seed: int) -> None:
        """All the questions with one order: what the model read of the outcomes serves every question."""
        nonlocal ready
        order = list(texts)
        random.Random(seed).shuffle(order)
        outcomes = "Course learning outcomes:\n" + "\n".join(f"{code}: {texts[code]}" for code in order)
        for n in asked:
            if failed.is_set():
                return
            question = f"Question:\n{questions[n].text[:LONGEST]}\n\n"
            try:
                answer = ask(outcomes, question + ASK, _one_of("outcome", order), seed)
                if n % TRIES == seed - 1:  # the tries share this work equally
                    fits = ask(outcomes, question + BELONGS, _one_of("answer", ["yes", "no"]), seed)
                    belongs[n] = isinstance(fits, dict) and fits.get("answer") == "yes"
            except BaseException:
                failed.set()
                raise
            code = answer.get("outcome") if isinstance(answer, dict) else None
            with lock:
                answers[n].append(code if code in order else None)
                if len(answers[n]) == TRIES:
                    ready += 1
                    done(ready)

    with ThreadPoolExecutor(TRIES) as pool:
        list(pool.map(one_try, range(1, TRIES + 1)))
    papers: dict[str, list[bool]] = {}
    for n in asked:
        papers.setdefault(_paper(questions[n]), []).append(belongs[n])
    foreign = {name for name, fits in papers.items() if 2 * sum(fits) < len(fits)}
    out = list(questions)
    for n, found in answers.items():
        seen = ", ".join(sorted({a for a in found if a}))
        agreed = None not in found and len(set(found)) == 1
        if agreed and _paper(out[n]) not in foreign:
            note = "" if belongs[n] else "This may not be a question of this course."
            out[n] = replace(out[n], outcome=found[0], note=f"{note} {out[n].note}".strip())
        else:
            note = f"Mateen's tries gave different outcomes: {seen}." if seen else "The model gave no answer."
            if agreed:
                note = f"This paper may not belong to this course. The closest outcome is {seen}."
            out[n] = replace(out[n], note=f"{note} {out[n].note}".strip())
    return out
