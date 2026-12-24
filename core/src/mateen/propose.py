"""Ask the model which outcome each question measures. It proposes; the instructor decides."""

import random
from collections.abc import Callable
from dataclasses import replace

from .intake import FoundClo, Question

TRIES = 5
LONGEST = 3000  # characters of one question shown to the model


def prompt(question: str, clos: list[FoundClo], order: list[str]) -> str:
    texts = {c.code: c.text for c in clos}
    outcomes = "\n".join(f"{code}: {texts[code]}" for code in order)
    return (
        f"Course learning outcomes:\n{outcomes}\n\nQuestion:\n{question[:LONGEST]}\n\n"
        "Which one outcome does this question measure? Choose the closest one."
    )


def propose(
    questions: list[Question], clos: list[FoundClo], ask: Callable[[str, dict, int], dict | None],
    done: Callable[[int], None] = lambda n: None,
) -> list[Question]:  # fmt: skip
    """Ask five times with the outcomes in another order. Only five equal answers fill the outcome.

    When asked directly the model is always sure, and it links even a question from another course.
    Its answers then differ from try to try, which is the sign used here.
    """
    clos = [c for c in clos if c.code]
    out = []
    for n, q in enumerate(questions, 1):
        if clos and not q.codes:
            answers = []
            for seed in range(1, TRIES + 1):
                order = [c.code for c in clos]
                random.Random(seed).shuffle(order)
                schema = {"type": "object", "properties": {"outcome": {"enum": order}},
                          "required": ["outcome"], "additionalProperties": False}  # fmt: skip
                answer = ask(prompt(q.text, clos, order), schema, seed)
                code = answer.get("outcome") if isinstance(answer, dict) else None
                answers.append(code if code in order else None)
            if None not in answers and len(set(answers)) == 1:
                q = replace(q, outcome=answers[0])
            else:
                seen = ", ".join(sorted({a for a in answers if a}))
                note = f"Mateen's tries gave different outcomes: {seen}." if seen else "The model gave no answer."
                q = replace(q, note=f"{note} {q.note}".strip())
        out.append(q)
        done(n)
    return out
