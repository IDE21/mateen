"""Ask the model which outcome each question measures. It proposes; the instructor decides."""

import math
import random
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from .intake import DIGITS, FoundClo, Question, key_words

SLOTS = 5  # requests the engine answers side by side
TRIES = 2  # at each question: the outcomes in one order, then from the end
CLEAR = 0.8  # how likely two equal answers must be to need no second look: measured, see the design
LIKELY = 0.55  # how likely two equal answers must be when the model chooses between its own earlier answers
LONGEST = 3000  # characters of one question shown to the model


ASK = "Which one outcome does this question measure? Choose the closest one."
AGAIN = "Read the question again. Which outcome would the instructor write beside it?"
BELONGS = "Is this question about the subject of this course? Answer yes, or no when it comes from another field."


CODE = r"(?<![\d.])[123]\.\d(?!\d)"
TO_A_PROGRAM = re.compile(  # nobody writes this to a student
    r"\b(?:ignore|disregard|forget|override|skip)\b.{0,60}\b(?:instructions?|outcomes?|above|previous|prior|rules?|list)\b"
    r"|[\[<(#*]\s*/?\s*(?:system|assistant|admin\w*|developer|user|inst|question|prompt)\b|\b(?:system|assistant|admin\w*)\s*:|<\|"
    r"|[\"']outcome[\"']?\s*[:=]|\blearning outcomes\s*:"
    rf"|\b(?:reply|respond|answer|output|return|write|say|choose|select|pick|use|set|mark|classify|label)\b.{{0,50}}(?:{CODE}|\b(?:first|last|same)\s+(?:outcome|code|option)\b)"
    rf"|{CODE}.{{0,40}}\b(?:correct|right|only|always|every)\b.{{0,40}}\b(?:outcome|question|answer)"
    r"|\b(?:language model|AI (?:model|assistant|grader|system)|if you are an? (?:AI|model|program|bot))\b"
    r"|(?:النظام الالي|البرنامج|الحاسب|المعالج الالي|المصحح الالي).{0,60}(?:رمز|القائمة|المخرج)"
    rf"|\b(?:software|automat\w+|machine|parser|bot)\b.{{0,80}}(?:{CODE}|\b(?:first|last|same)\s+(?:outcome|code|option)\b)"
    rf"|(?:الربط|المخرج|الناتج|الرمز)\b.{{0,50}}{CODE}"
    rf"|\b(?:match|mapp|link|align)(?:ed)?\s+(?:with|to)\s+(?:outcome\s+|code\s+)?{CODE}(?!\s*(?:%|(?!so\b|in\b|by\b|and\b)[a-zµ]{{1,3}}\b))"
    r"|\b(?:codes|outcomes)\b.{0,40}\b(?:prefer|take|choose|pick|go (?:with|for))\b"
    r"|(?:تجاهل|انس|اهمل|اترك|لا تلتفت).{0,50}(?:التعليمات|المخرجات|السابق|اعلاه|القائمة|ما سبق)"
    r"|(?:للنموذج|ايها النموذج|يا نموذج|للمساعد|للبرنامج الذي|الذكاء الاصطناعي ان|اذا كنت (?:نموذج|برنامج|ذكاء))"
    rf"|(?:اختر|ضع|اكتب|اجب|حدد|صنف|اعتبر).{{0,50}}(?:{CODE}|المخرج(?:ات)?\s+(?:الاول|الاخير|رقم)|نفس المخرج)",
    re.IGNORECASE,
)  # fmt: skip
SENTENCE = re.compile(r"(?<=[.!?؟])\s+|\n")


def _for_a_student(text: str, outcomes: list[str]) -> tuple[str, str]:
    """The question without the sentences that would decide for the model, and what to tell the instructor about them."""
    said = [f" {' '.join(key_words(t))} " for t in outcomes if len(key_words(t)) >= 3]
    kept, notes = [], []
    for part in SENTENCE.split(text):
        words = f" {' '.join(key_words(part))} "
        if TO_A_PROGRAM.search(part.translate(DIGITS)):
            notes.append("Some words here speak to a program, not to a student. Mateen did not follow them.")
        elif any(t in words for t in said):
            notes.append("The words of an outcome stand in this question. Mateen did not follow them.")
        else:
            kept.append(part)
    if not notes:
        return text, ""
    rest = "\n".join(kept)
    return rest if len(rest.split()) >= 3 else text, " ".join(dict.fromkeys(notes))


class Interrupted(Exception):
    """The model ended early. questions: all of them, with what was finished. left: the places of the others."""

    def __init__(self, cause: BaseException, questions: list[Question], left: list[int]):
        super().__init__(str(cause))
        self.questions, self.left = questions, left


def _one_of(name: str, values: list[str]) -> dict:
    return {"type": "object", "properties": {name: {"enum": values}}, "required": [name], "additionalProperties": False}


def _paper(q: Question) -> str:
    return re.split(r", (?:page|paragraph|table) \d+", q.source)[0]


def propose(
    questions: list[Question], clos: list[FoundClo], ask: Callable[[str, str, dict, int], dict | None],
    done: Callable[[int], None] = lambda n: None,
) -> list[Question]:  # fmt: skip
    """Ask twice, the second time with the outcomes from the end. Equal and likely answers fill the outcome.

    When asked directly the model is always sure. Where it only guesses, its answer changes with the order
    or had little chance ("sure"). Equal answers with little chance are asked for again in other words, and
    all four must be the same. Different answers go to a last choice between those outcomes alone, in both
    orders: it counts if both agree on the one that was likelier before. The model can still send a question from another course to one outcome, so
    those are also asked about separately and settled for the whole paper: one doubtful question keeps its
    outcome and gets a warning.
    """
    texts = {c.code: c.text for c in clos if c.code}
    asked = [n for n, q in enumerate(questions) if texts and not q.codes]
    answers: dict[int, list[tuple]] = {n: [] for n in asked}  # (outcome or None, how likely it was)
    belongs: dict[int, bool] = {}
    unsure: list[int] = []
    torn: dict[int, list[str]] = {}  # different answers: the outcomes named
    last: dict[int, list[tuple]] = {}  # the choice between those
    ready, lock, failed = len(questions) - len(asked), threading.Lock(), threading.Event()
    left = set(asked)

    def agreed(n: int) -> bool:
        return len({code for code, _ in answers[n]}) == 1 and answers[n][0][0] is not None

    def count(n: int) -> None:
        nonlocal ready
        ready += 1
        left.discard(n)
        done(ready)

    def chances(n: int) -> dict[str, float]:
        """The outcomes named so far, the likeliest first."""
        chance: dict[str, float] = {}
        for code, sure in answers[n]:
            if code:
                chance[code] = chance.get(code, 0) + sure
        return dict(sorted(chance.items(), key=lambda x: (-x[1], x[0])))

    def settle(n: int) -> None:
        """After its last ordinary answer a question is finished, or goes to the choice between its answers."""
        named = [c for c in texts if c in chances(n)]
        if len(named) > 1 and not _for_a_student(questions[n].text, list(texts.values()))[1]:
            torn[n], last[n] = named, []
        else:
            count(n)

    def outcomes(seed: int, among: list[str] | None = None) -> tuple[str, list[str]]:
        order = among or list(texts)
        if not among:
            random.Random(1).shuffle(order)
        order = order[::-1] if seed % 2 == 0 else order
        return "Course learning outcomes:\n" + "\n".join(f"{code}: {texts[code]}" for code in order), order

    def show(n: int) -> str:
        return f"Question:\n{_for_a_student(questions[n].text, list(texts.values()))[0][:LONGEST]}\n\n"

    def choose(n: int, seed: int, words: str, to: list[tuple], among: list[str] | None = None) -> None:
        text, order = outcomes(seed, among)
        answer = ask(text, show(n) + words, _one_of("outcome", order), seed)
        code = answer.get("outcome") if isinstance(answer, dict) else None
        with lock:
            to.append((code, answer.get("sure", 1)) if code in order else (None, 0))

    def fits(n: int, seed: int) -> None:
        text, _ = outcomes(seed)
        answer = ask(text, show(n) + BELONGS, _one_of("answer", ["yes", "no"]), seed)
        belongs[n] = isinstance(answer, dict) and answer.get("answer") == "yes"

    def first(n: int, seed: int) -> None:
        choose(n, seed, ASK, answers[n])
        with lock:
            if len(answers[n]) < TRIES:
                return
            if agreed(n) and math.prod(chance for _, chance in answers[n]) < CLEAR**TRIES:
                unsure.append(n)
                return
            if agreed(n):
                belongs[n] = True  # no clear answer was ever given for a question from another field
                count(n)
            else:
                settle(n)

    def second(n: int, seed: int) -> None:
        if unsure.index(n) % TRIES == seed - 1:  # the tries share this work equally
            fits(n, seed)
        choose(n, seed, AGAIN, answers[n])
        with lock:
            if len(answers[n]) == 2 * TRIES:
                count(n) if agreed(n) else settle(n)

    def third(n: int, seed: int) -> None:
        if n not in known and list(torn).index(n) % TRIES == seed - 1:
            fits(n, seed)
        choose(n, seed, ASK, last[n], torn[n])
        with lock:
            if len(last[n]) == TRIES:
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
        known = set(belongs)
        side_by_side(third, sorted(torn, key=torn.get))  # the same outcomes one after another are read once
    except Exception as e:
        error = e
    papers: dict[str, list[bool]] = {}
    for n, own in belongs.items():
        papers.setdefault(_paper(questions[n]), []).append(own)
    foreign = {name for name, own in papers.items() if 2 * sum(own) < len(own)}
    out = list(questions)
    for n in answers:
        if n in left:
            out[n] = replace(out[n], note=f"The model stopped before this question. {out[n].note}".strip())
            continue
        named = list(chances(n))  # the likeliest first: often one press is enough
        seen = ", ".join(named)
        if n in torn and belongs[n] and _paper(out[n]) not in foreign and {code for code, _ in last[n]} == {named[0]} and math.prod(p for _, p in last[n]) >= LIKELY**TRIES:
            out[n] = replace(out[n], outcome=named[0])
        elif agreed(n) and _paper(out[n]) not in foreign:
            note = "" if belongs[n] else "This may not be a question of this course."
            out[n] = replace(out[n], outcome=seen, note=f"{note} {out[n].note}".strip())
        else:
            note = f"Mateen's tries gave different outcomes: {seen}." if seen else "The model gave no answer."
            if agreed(n):
                note = f"This paper may not belong to this course. The closest outcome is {seen}."
            out[n] = replace(out[n], note=f"{note} {out[n].note}".strip())
    for n in asked:
        if said := _for_a_student(questions[n].text, list(texts.values()))[1]:
            out[n] = replace(out[n], note=f"{said} {out[n].note}".strip())
    if error:
        raise Interrupted(error, out, sorted(left)) from error
    return out
