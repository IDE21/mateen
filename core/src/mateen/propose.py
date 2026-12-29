"""Ask the model which outcome each question measures. It proposes; the instructor decides."""

import math
import random
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from .intake import DIGITS, FoundClo, Question, key_words

SLOTS = 5  # requests the engine answers side by side: four looks, and the question whether it belongs here
LOOKS = 4  # at each question at once: the outcomes alone and with examples, each in one order and from the end
ENOUGH = 1.0  # how far the first outcome must lead the next after four looks: the mean of ln(chance), measured, see the design
SETTLED = 0.4  # the same after eight looks
CLEAR = 0.8  # how likely an outcome must be in both looks without examples to need no question whether it belongs here
HERE = 0.4  # a paper belongs to this course when its questions do, on the mean, with at least this chance
STRANGE = 0.25  # a question under this chance gets a warning
LONGEST = 3000  # characters of one question shown to the model


ASK = "Which one outcome does this question measure? Choose the closest one."
SUBJECT = (
    "Which one outcome does this question measure? Look first at the subject of the question and find the outcomes that speak of that subject. "
    "If more than one does, look at what the student must do: say or explain what is known, work something out, build or write something, judge, or behave."
)
EXAMPLES = (
    "Write three short exam questions that measure this outcome and no other one in the list, about three different things. "
    "At most 12 words each. In the language of the outcome."
)
OTHERS = (  # for a question that is still close: they name other things than the first three do
    "Write three short exam questions that measure this outcome and no other one in the list. Each asks about another specific thing that is taught under it, "
    "and names that thing instead of repeating the words of the outcome. At most 12 words each. In the language of the outcome."
)
THREE = {
    "type": "object", "properties": {"examples": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3}},
    "required": ["examples"], "additionalProperties": False,
}  # fmt: skip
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
    """Look at each question four times, and add up how likely each outcome was every time.

    The model first writes three examples of questions for each outcome: two looks have them and two do not.
    A question whose first outcome does not lead clearly gets four more looks with other examples,
    and stays empty if two outcomes are still close. The model can send a question from another course
    to one outcome, so a question that was not clear without the examples is also asked about separately,
    and that is settled for the whole paper: one doubtful question keeps its outcome and gets a warning.
    """
    texts = {c.code: c.text for c in clos if c.code}
    asked = [n for n, q in enumerate(questions) if texts and not q.codes]
    looks: dict[int, list[dict[str, float] | None]] = {n: [] for n in asked}  # how likely each outcome was
    belongs: dict[int, float] = {}  # how likely it is a question of this course
    waits: dict[int, int] = {}  # answers that a question still needs
    ready, lock, failed = len(questions) - len(asked), threading.Lock(), threading.Event()
    left = set(asked)
    shown = {n: _for_a_student(questions[n].text, list(texts.values())) for n in asked}

    def count(n: int) -> None:
        nonlocal ready
        ready += 1
        left.discard(n)
        done(ready)

    def ranked(n: int) -> list[tuple[str, float]]:
        """The outcomes, the likeliest first, by the mean of ln(chance) in the looks that could be read."""
        seen = [look for look in looks[n] if look]
        means = {c: sum(math.log(look.get(c, 0) + 1e-4) for look in seen) / len(seen) for c in texts} if seen else {}
        return sorted(means.items(), key=lambda x: (-x[1], x[0]))

    def leads(n: int, limit: float) -> bool:
        order = ranked(n)
        return None not in looks[n] and bool(order) and (len(order) == 1 or order[0][1] - order[1][1] >= limit)

    def example(code: str, words: str) -> str:
        found = ask(listed(list(texts), texts), f"Think of the outcome {code}: {texts[code]}\n{words}", THREE, 1)
        found = found.get("examples") if isinstance(found, dict) else None
        some = " / ".join(" ".join(str(x).split()) for x in found)[:300] if isinstance(found, list) else ""
        return f"{texts[code]} (for example: {some})" if some else texts[code]

    def examples(words: str) -> dict[str, str]:
        with ThreadPoolExecutor(LOOKS) as pool:
            return dict(zip(texts, pool.map(lambda code: example(code, words), texts), strict=True))

    def listed(order: list[str], words: dict[str, str]) -> str:
        return "Course learning outcomes:\n" + "\n".join(f"{code}: {words[code]}" for code in order)

    def show(n: int) -> str:
        return f"Question:\n{shown[n][0][:LONGEST]}\n\n"

    def look(n: int, seed: int) -> None:
        order = list(texts)
        random.Random(2 if seed > LOOKS + 2 else 1).shuffle(order)
        order = order[::-1] if seed % 2 == 0 else order
        words = wide if seed > 2 else texts
        answer = ask(listed(order, words), show(n) + (SUBJECT if seed > 2 else ASK), _one_of("outcome", order), seed)
        code = answer.get("outcome") if isinstance(answer, dict) else None
        chances = None
        if code in texts:
            sure = answer.get("sure", 1)
            chances = answer.get("chances") or {c: sure if c == code else (1 - sure) / max(len(texts) - 1, 1) for c in texts}
        with lock:
            looks[n].append(chances)
            if seed <= 2:
                alone[n].append(max(chances, key=chances.get) if chances and max(chances.values()) >= CLEAR else "")
            finished(n)

    def fits(n: int, seed: int) -> None:
        answer = ask(listed(list(texts), texts), show(n) + BELONGS, _one_of("answer", ["yes", "no"]), seed)
        with lock:
            belongs[n] = answer.get("chance", float(answer.get("answer") == "yes")) if isinstance(answer, dict) else 0.0
            finished(n)

    def finished(n: int) -> None:
        """One answer more. After the first four looks a question is settled, or waits for the others."""
        waits[n] -= 1
        if waits[n]:
            return
        if n not in once:
            once.add(n)
            if not alone[n][0] or alone[n][0] != alone[n][1]:
                doubtful.append(n)
            more = not leads(n, ENOUGH) and None not in looks[n] and not shown[n][1]
            waits[n] = LOOKS * more + (n in doubtful[-1:])
            if more:
                close.append(n)
            if waits[n]:
                return
        count(n)

    def side_by_side(work: list[tuple[Callable[[int, int], None], list[int], int]]) -> None:
        """One order for all the questions: what the model read of the outcomes serves every one."""

        def one(step: Callable[[int, int], None], numbers: list[int], seed: int) -> None:
            for n in numbers:
                if failed.is_set():
                    return
                try:
                    step(n, seed)
                except BaseException:
                    failed.set()
                    raise

        with ThreadPoolExecutor(len(work)) as pool:
            for task in [pool.submit(one, *each) for each in work]:
                task.result()

    alone: dict[int, list[str]] = {n: [] for n in asked}  # what the looks without examples found clear
    once: set[int] = set()  # had their first four looks
    doubtful: list[int] = []
    close: list[int] = []
    error = None
    try:
        if asked:
            wide = examples(EXAMPLES)
            waits = dict.fromkeys(asked, LOOKS)
            side_by_side([(look, asked, seed) for seed in range(1, LOOKS + 1)])
            again = sorted(close)
            wide = examples(OTHERS) if again else wide
            side_by_side([*((look, again, LOOKS + seed) for seed in range(1, LOOKS + 1)), (fits, sorted(doubtful), 1)])
    except Exception as e:
        error = e
    papers: dict[str, list[float]] = {}
    for n in asked:
        if n not in left:
            papers.setdefault(_paper(questions[n]), []).append(belongs.get(n, 1.0))
    foreign = {name for name, own in papers.items() if sum(own) < HERE * len(own)}
    out = list(questions)
    for n in asked:
        if n in left:
            out[n] = replace(out[n], note=f"The model stopped before this question. {out[n].note}".strip())
            continue
        order = ranked(n)
        first = order[0][0] if order else ""
        if leads(n, ENOUGH if len(looks[n]) == LOOKS else SETTLED):
            if _paper(out[n]) in foreign:
                note, first = f"This paper may not belong to this course. The closest outcome is {first}.", ""
            else:
                note = "" if belongs.get(n, 1.0) >= STRANGE else "This may not be a question of this course."
            out[n] = replace(out[n], outcome=first)
        else:
            near = [c for c, mean in order if mean >= order[0][1] - 2][:3]  # often one press is enough
            note = f"Mateen's tries gave different outcomes: {', '.join(near if len(near) > 1 else [c for c, _ in order[:2]])}." if order else "The model gave no answer."
        out[n] = replace(out[n], note=f"{note} {out[n].note}".strip())
        if shown[n][1]:
            out[n] = replace(out[n], note=f"{shown[n][1]} {out[n].note}".strip())
    if error:
        raise Interrupted(error, out, sorted(left)) from error
    return out
