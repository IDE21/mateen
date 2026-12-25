"""Ask the model which outcome each question measures. It proposes; the instructor decides."""

import math
import random
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from .intake import FoundClo, Question

SLOTS = 5  # requests the engine answers side by side
TRIES = 2  # at each question: the outcomes in one order, then from the end
CLEAR = 0.8  # how likely two equal answers must be to need no second look: measured, see the design
LONGEST = 3000  # characters of one question shown to the model


ASK = "Which one outcome does this question measure? Choose the closest one."
AGAIN = "Read the question again. Which outcome would the instructor write beside it?"
BELONGS = "Is this question about the subject of this course? Answer yes, or no when it comes from another field."


class Interrupted(Exception):
    """The model ended early. questions: all of them, with what was finished. left: the places of the others."""

    def __init__(self, cause: BaseException, questions: list[Question], left: list[int]):
        super().__init__(str(cause))
        self.questions, self.left = questions, left


def _one_of(name: str, values: list[str]) -> dict:
    return {"type": "object", "properties": {name: {"enum": values}}, "required": [name], "additionalProperties": False}


def _paper(q: Question) -> str:
    return re.split(r", (?:paragraph|table) \d+", q.source)[0]


def propose(
    questions: list[Question], clos: list[FoundClo], ask: Callable[[str, str, dict, int], dict | None],
    done: Callable[[int], None] = lambda n: None,
) -> list[Question]:  # fmt: skip
    """Ask twice, the second time with the outcomes from the end. Equal and likely answers fill the outcome.

    When asked directly the model is always sure. Where it only guesses, its answer changes with the order
    or had little chance ("sure"). Equal answers with little chance are asked for again in other words, and
    all four must be the same. The model can still send a question from another course to one outcome, so
    those are also asked about separately and settled for the whole paper: one doubtful question keeps its
    outcome and gets a warning.
    """
    texts = {c.code: c.text for c in clos if c.code}
    asked = [n for n, q in enumerate(questions) if texts and not q.codes]
    answers: dict[int, list[tuple]] = {n: [] for n in asked}  # (outcome or None, how likely it was)
    belongs: dict[int, bool] = {}
    unsure: list[int] = []
    ready, lock, failed = len(questions) - len(asked), threading.Lock(), threading.Event()
    left = set(asked)

    def agreed(n: int) -> bool:
        return len({code for code, _ in answers[n]}) == 1 and answers[n][0][0] is not None

    def count(n: int) -> None:
        nonlocal ready
        ready += 1
        left.discard(n)
        done(ready)

    def outcomes(seed: int) -> tuple[str, list[str]]:
        order = list(texts)
        random.Random(1).shuffle(order)
        order = order[::-1] if seed % 2 == 0 else order
        return "Course learning outcomes:\n" + "\n".join(f"{code}: {texts[code]}" for code in order), order

    def show(n: int) -> str:
        return f"Question:\n{questions[n].text[:LONGEST]}\n\n"

    def choose(n: int, seed: int, words: str) -> None:
        text, order = outcomes(seed)
        answer = ask(text, show(n) + words, _one_of("outcome", order), seed)
        code = answer.get("outcome") if isinstance(answer, dict) else None
        with lock:
            answers[n].append((code, answer.get("sure", 1)) if code in order else (None, 0))

    def first(n: int, seed: int) -> None:
        choose(n, seed, ASK)
        with lock:
            if len(answers[n]) < TRIES:
                return
            if agreed(n) and math.prod(chance for _, chance in answers[n]) < CLEAR**TRIES:
                unsure.append(n)
                return
            if agreed(n):
                belongs[n] = True  # no clear answer was ever given for a question from another field
            count(n)

    def second(n: int, seed: int) -> None:
        if unsure.index(n) % TRIES == seed - 1:  # the tries share this work equally
            text, _ = outcomes(seed)
            fits = ask(text, show(n) + BELONGS, _one_of("answer", ["yes", "no"]), seed)
            belongs[n] = isinstance(fits, dict) and fits.get("answer") == "yes"
        choose(n, seed, AGAIN)
        with lock:
            if len(answers[n]) == 2 * TRIES:
                count(n)

    def side_by_side(step: Callable[[int, int], None], numbers: list[int]) -> None:
        """One order for all the questions: what the model read of the outcomes serves every one."""

        def one(seed: int) -> None:
            for n in numbers:
                if failed.is_set():
                    return
                try:
                    step(n, seed)
                except BaseException:
                    failed.set()
                    raise

        with ThreadPoolExecutor(TRIES) as pool:
            list(pool.map(one, range(1, TRIES + 1)))

    error = None
    try:
        side_by_side(first, asked)
        side_by_side(second, unsure)
    except Exception as e:
        error = e
    papers: dict[str, list[bool]] = {}
    for n, fits in belongs.items():
        papers.setdefault(_paper(questions[n]), []).append(fits)
    foreign = {name for name, fits in papers.items() if 2 * sum(fits) < len(fits)}
    out = list(questions)
    for n, found in answers.items():
        if n in left:
            out[n] = replace(out[n], note=f"The model stopped before this question. {out[n].note}".strip())
            continue
        seen = ", ".join(sorted({code for code, _ in found if code}))
        if agreed(n) and _paper(out[n]) not in foreign:
            note = "" if belongs[n] else "This may not be a question of this course."
            out[n] = replace(out[n], outcome=seen, note=f"{note} {out[n].note}".strip())
        else:
            note = f"Mateen's tries gave different outcomes: {seen}." if seen else "The model gave no answer."
            if agreed(n):
                note = f"This paper may not belong to this course. The closest outcome is {seen}."
            out[n] = replace(out[n], note=f"{note} {out[n].note}".strip())
    if error:
        raise Interrupted(error, out, sorted(left)) from error
    return out
