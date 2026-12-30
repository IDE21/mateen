"""Reads a course plan by what stands in it, whatever its headings say. Used only for what the headings did not tell (`intake.py`).

Outcomes begin with a verb, shares make a hundred beside names of activities, and topics stand beside weeks or lectures that are counted.
"""

import re

from . import intake as i
from .verbs import ARABIC, ENGLISH

MORE = frozenset("""
explain describe define list name outline recall recognise recognize understand know illustrate show relate locate label match draft sketch shade tune fit find derive estimate simulate configure install
deploy debug operate handle use employ produce generate compose edit revise review argue defend debate reflect act behave adopt protect follow comply appreciate cite support handle combine integrate
differentiate predict infer examine investigate inspect monitor verify validate check trace convert transform simplify model map plot graph take give make carry treat care administer teach negotiate set run
interpret optimise optimize discover detect tackle resolve
acquire adapt adjust advocate align allocate appraise arrange articulate assemble attribute break categorise categorize characterise characterize choose cite clarify collect combine complete conceptualise
conclude contribute convey coordinate correct correlate critique decide deduce deliver depict devise differentiate direct dissect elaborate embed employ engage enhance ensure establish explore express
extend extract extrapolate facilitate forecast gather guide hypothesise hypothesize improve incorporate indicate initiate inform instruct interact interview introduce investigate isolate judge learn listen
maintain manipulate mix modify motivate narrate navigate observe obtain originate outline overcome paraphrase persuade practise prescribe prioritise prioritize prevent promote pronounce provide qualify
quantify rearrange recommend reconstruct refine relate remember reorganise replace replicate reproduce respond restate restore retrieve rewrite separate serve share solve specify speak spell supervise
synthesise synthesize tabulate tell think transcribe undertake utilise utilize visualise visualize volunteer
""".split())  # fmt: skip
EITHER = frozenset("""
research survey study question point document chart detail exhibit display structure process experiment approach balance contrast diagram frame schedule sequence sort support train transfer control count
rate rank quote report weigh place size advise
""".split())  # a verb only after a sentence that promises one: "Research questions" is a topic
MASDARS = frozenset(w.translate(i.DIGITS).replace("ى", "ي").replace("ة", "ه") for w in ARABIC.values())
NOUNS = frozenset("يوم يومي يوميا يوميات يناير يوليو يونيو يمين يسار يدوي يد".split())  # they begin with a ya too
ACTIVITY = re.compile(
    r"\b(?:exams?|tests?|quiz(?:zes)?|mid-?terms?|finals?|projects?|home\s?works?|assignments?|labs?|laboratory|reports?|participation|attendance|presentations?|papers?|portfolio|essays?|case|proposal|practical|coursework|debate|sketchbook)\b"
    r"|اختبار|امتحان|نصفي|نهائي|فصلي|واجب|مشروع|بحث|مشارك|حضور|تقرير|تقارير|عرض|عملي|معمل|أعمال", re.IGNORECASE)  # fmt: skip
NUMBER = re.compile(r"\s*[%(]?\s*\d+(?:\.\d+)?\s*(?:%|marks?|points?|pts?|درج(?:ة|ات))?\s*\)?\s*", re.IGNORECASE)
ABLE = re.compile(r"(?:\bable to|\bability to|\bskills?\s+you\s+will\s+\w+|\b(?:you|students?|learners?|graduates?)\s+(?:will|can|should)(?:\s+be\s+able\s+to)?|قادر[اةه]?\s+علي(?:\s+ان)?|(?:يستطيع|يتمكن|يتوقع|نتوقع)\b.*\bان|تمكين\s+\S+\s+من)\s*[:.…]*\s*", re.IGNORECASE)
STUDENT = re.compile(r"\b(?:students?|learners?|graduates?)\b.*:\s*$|(?:الطالب|الطالبه|الطلاب|المتعلم|الخريج)\b.*:\s*$", re.IGNORECASE)  # only verbs count after it
LEARN = re.compile(r"outcomes?|\blearn|\bgoals?\b|objectives?|competenc|نواتج|مخرجات|اهداف|يتعلم|جداره|جدارات|المهاره|يتقن|ستتقن|يحققه", re.IGNORECASE)
COVER = re.compile(r"\b(?:sessions|topics?|contents?|cover(?:ed|s|age)?|study|schedule|plan|lectures?|syllabus)\b|مواضيع|موضوعات|محاور|محتوي|مفردات|ندرس|يدرس|الجدول", re.IGNORECASE)
LECTURED = re.compile(r"\bweek|جدول\s+(?:المحاضرات|الاسابيع|الدروس)|\bالاسابيع|\bاسبوع", re.IGNORECASE)
BOOKS = re.compile(r"reading|reference|bibliograph|textbook|مراجع|مرجع|قراءات|كتاب|الكتب|مصادر", re.IGNORECASE)
WEEKLY = re.compile(r"weeks?|wk|lectures?|sessions?|class|day|units?|modules?|chapters?|الاسبوع|اسبوع|المحاضره|محاضره|اللقاء|لقاء|الوحده|وحده")
REPORT = re.compile(r"course\s+report|تقرير\s+(?:ال)?مقرر|actual(?:\s+level)?$|المستوي\s+الفعلي", re.IGNORECASE)
DOING = re.compile(r"activit|strateg|homework|assignment|reading|reference|due\b|انشطه|نشاط|استراتيجي|مرجع|واجب|قراءه", re.IGNORECASE)
PAGE = re.compile(r"\.{4,}|…{2,}|^\s*[+\-]\s*\d")  # of a table of contents, or a difference
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATE = rf"(?:{_MONTH}\s*\d{{1,2}}|\d{{1,2}}\s*{_MONTH}|\d{{1,2}}\s*[/\-.]\s*\d{{1,2}}(?:\s*[/\-.]\s*\d{{2,4}})?)"
DATE_HEAD = re.compile(r"\bdates?\b|\bdays?\b|تاريخ|اليوم", re.IGNORECASE)
SOME_DATE = re.compile(rf"{_DATE}(?:\s*(?:[-–]|to)\s*(?:{_DATE}|\d{{1,2}}))?", re.IGNORECASE)
ORDER = {w.translate(i.DIGITS).replace("ى", "ي").replace("ة", "ه"): n for w, n in i.ORDER.items()}
_WORDS = "|".join(w.replace(" ", r"\s+") for w in sorted(ORDER, key=len, reverse=True))
COUNTED = re.compile(rf"(?P<word>[^\W\d_]{{3,}}\s*)?#?\s*(?:(?P<n>\d{{1,2}})(?:\s*[-–]\s*(?P<to>\d{{1,2}}))?|(?P<said>{_WORDS})|(?P<letter>(?<=[a-z]\s)[a-h]))(?!\w)", re.IGNORECASE)
CODE = re.compile(r"(?<![^\W_])(?:[A-Z]{2,5}\s?[-–]?\s?\d{3,4}[A-Z]?|[\u0621-\u064a]{2,4}\s?[-–]?\s?\d{3,4})(?![^\W_])")
NO_CODE = re.compile(r"\s*(?:رقم|رمز|مقرر|عام|سنه|سنة|من|غرفه|غرفة|قاعه|قاعة|مبني|مبنى|شعبه|شعبة|ساعه|ساعة|هاتف|ROOM|FALL|TEL|EXT|YEAR|PAGE)\b")
TITLED = re.compile(r"(?:(?:course|subject|module|unit)\s+)?(?:title|name)(?:\s+of\s+(?:the\s+)?course)?|course|subject|(?:(?:اسم|عنوان|مسمي|توصيف|وصف|خطه)\s+)?(?:المقرر|مقرر|الماده)(?:\s+الدراسي)?|المسمي|الاسم|العنوان", re.IGNORECASE)
CODED = re.compile(r"(?:(?:course|subject|module|unit)\s+)?(?:code|id|number|no\.?|#)|course|(?:(?:رقم|رمز|كود)\s+(?:و\s*)?)*(?:رقم|رمز|كود)\s+(?:المقرر|الماده)|الرقم|الرمز|الكود|رمزها|رمزه|المقرر", re.IGNORECASE)
KIND = re.compile(r"^\s*(?:(?:توصيف|وصف|خطه|خطة|دليل|الطالب|course|syllabus|outline)\s+)*(?:the\s+)?(?:ل?مقرر|المقرر|course|syllabus)(?:\s+(?:ال)?دراسي)?\s*[:\-–]?\s+", re.IGNORECASE)
LABEL_WORD = re.compile(r"(?:course|code|number|no\.?|title|name|hours?|subject|weeks?|credits?|(?:ال)?دراسي|الرقم|رقم|الرمز|رمز|الساعات)[:/&]?", re.IGNORECASE)
ASIDE = re.compile(r"\d|credits?|section|semester|term\b|instructor|شعبه|ساع|الفصل|قسم|كليه", re.IGNORECASE)


def plain(text: str) -> str:
    """For comparing only: one form of alef, ya and ta marbuta, without vowel marks."""
    return i._clean(text).translate(i.DIGITS).replace("ى", "ي").replace("ة", "ه")


def _promises(text: str) -> bool:
    """ "... the student will be able to": what comes after it are outcomes."""
    m = ABLE.search(plain(text))
    return bool(m) and m.end() == len(plain(text))


def begins_with_verb(text: str, third: bool = False) -> bool:
    """third: also "Places" and "Weighs", which may be nouns elsewhere."""
    words = re.sub(r"^(?:ان|to)\s+", "", plain(text).lower()).split()
    if len(words) < 2:
        return False
    first = words[0].strip(".,:;")
    if not first or _promises(text):
        return False
    if "\u0621" <= first[0] <= "\u064a":
        return third and first in MASDARS or len(first) > 1 and first[0] == "ي" and first not in NOUNS or first[0] == "ت" and "ي" + first[1:] in ARABIC
    known = ENGLISH.keys() | MORE
    return first in known or third and any(w in known or w in EITHER for w in (first, first.removesuffix("s"), first.removesuffix("es")))


def _said(text: str) -> str:
    """A line without its number, letter or point."""
    if m := i.OUTCOME_LINE.fullmatch(text.translate(i.LATIN).strip()):
        return i._clean(m["text"])
    text = i.IN_WORDS.sub("", text)
    return i._clean(re.sub(r"^\s*(?:\d{1,2}\s*[.:)/\-–]\s*(?=[^\W\d_])|[A-Za-z]{1,4}\s?\d{1,2}\s*[.:)\-–]\s+|(?:[A-Za-z]|[أ-ي])\s*[.:)\-–]\s+)", "", text.translate(i.LATIN)))


def _of_paper(text: str) -> bool:
    return bool(i.MARKS.search(i._digits(text)) or re.search(r"\d\s*%", text.translate(i.LATIN))) or text.rstrip().endswith(("?", "؟"))


def _even(rows) -> bool:
    return bool(rows) and len({len(r) for r in rows}) == 1


# --- Outcomes


def _beside_domains(rows: list[list[str]], at: int) -> bool:
    """Whether each text of column at stands beside Knowledge, Skills or Values, or under it. Ways to teach may do so too: they are no verbs."""
    for n in range(at):
        cells = [i._clean(row[n]) for row in rows]
        titles = [c for c in cells if c]
        if titles and cells[0] and len(set(titles)) > 1 and all(len(c.split()) < 5 and i.DOMAIN_TITLE.match(c) for c in titles):
            return sum(begins_with_verb(_said(row[at])) for row in rows) * 2 >= len(rows)
    return False


def _outcome_column(rows: list[list[str]], source: str, promised: bool = False) -> list:
    """promised: the line above says that outcomes follow, so they need not begin with a verb that is known."""
    if not _even(rows) or _topic_column(rows, source, strict=True):
        return []
    best: tuple = (0, [])
    for at in range(len(rows[0])):
        out, skipped, fits = [], 0, True
        heads = [n for n, row in enumerate(rows[:3]) if len(row[at].split()) < 9 and LEARN.search(plain(row[at])) and not i.PLO_HEAD.search(row[at])]
        body = [i._clean(row[at]) for row in rows[(heads[-1] + 1 if heads else 0) :]]
        sorted_out = not heads and _beside_domains(rows, at)
        loose = (promised or bool(heads) or sorted_out) and len(body) > 1 and all((len(c.split()) > 2 or sorted_out and begins_with_verb(c)) and not PAGE.search(c) and not NUMBER.fullmatch(c) for c in body)
        for r, row in enumerate(rows, 1):
            cell = i._clean(row[at])
            text = _said(cell)
            title = len(cell.split()) < 5 and bool(LEARN.search(plain(cell)) or i.DOMAIN_TITLE.match(cell))
            if (begins_with_verb(text) or loose and r > (heads[-1] + 1 if heads else 0) and not _promises(cell)) and not title and not (len(row) > 1 and len(set(row)) == 1):
                code = next((c for x in row[: at + 1] if (c := i._code_of(x, ""))), "") or ((m := i.IN_FRONT.match(cell.translate(i.DIGITS))) and i._code_of(m[1], "")) or ""
                out.append(i.FoundClo(code, i.DOMAINS.get(code[:1], ""), text, "", i._row(source, r)))
                fits = fits and not _of_paper(cell)
            elif not out and skipped < 3 and not DOING.search(plain(cell)):
                skipped += 1
            elif cell and not title:
                fits = False
        words = sum(len(c.text.split()) for c in out) / max(len(out), 1)
        if fits and len({re.sub(r"\d+", "", c.text) for c in out}) == len(out) > 1 and words > best[0]:
            best = (words, out)
    return best[1]


def _outcomes_in_line(text: str, source: str) -> list:
    """ "... able to (1) classify costs, (2) prepare a budget, and (3) analyse a variance." """
    lead = ABLE.search(plain(text))
    if not lead or lead.end() >= len(plain(text)):
        return []
    said = i._clean(text)[i._same_place(i._clean(text), lead.end()) :].rstrip(".")
    counted = r"\s*[,،;؛]?\s*(?:and\s+|و\s*)?[(\[]?\d{1,2}[)\].]\s*"
    pieces = [p for p in re.split(counted if re.search(r"[(\[]?\d[)\].]", said) else r"\s*[;؛,،]\s*(?:and\s+)?", said.translate(i.LATIN)) if p.strip()]
    return [i.FoundClo("", "", i._clean(p), "", source) for p in pieces] if len(pieces) > 1 and all(begins_with_verb(p) for p in pieces) else []


def _outcome_lines(blocks) -> list:
    for n, block in enumerate(blocks):
        if block[0] == "t":
            continue
        text = plain(block[1])
        lead = ABLE.search(text)
        able = bool(lead) and lead.end() == len(text)
        if not able and (inline := _outcomes_in_line(block[1], block[2])):
            return inline
        student = bool(STUDENT.search(text))
        if not able and not student and not (LEARN.search(text) and len(text.split()) < 9):
            continue
        out = []
        for k, (kind, said, source, signed) in enumerate(blocks[n + 1 :], n + 1):
            line = _said(said) if kind == "p" else ""
            marked = signed or line != i._clean(said) if kind == "p" else False
            if kind == "p" and not marked and len(line.split()) < 5 and (LEARN.search(plain(line)) or i.DOMAIN_TITLE.match(line)):
                continue  # "Skill outcomes" between them
            if kind == "t" or _of_paper(said) or not (begins_with_verb(line, third=able or student) or able and marked and len(line.split()) > 1
                    or able and len(line.split()) > 2 and k + 1 < len(blocks) and blocks[k + 1][0] == "p" and begins_with_verb(_said(blocks[k + 1][1]), third=True)):
                if not out and kind == "p" and ABLE.search(plain(said)):
                    able = True
                    continue
                break
            code = (m := i.OUTCOME_LINE.fullmatch(said.translate(i.LATIN).strip())) and i._code_of(m["code"] or m["letter"] or "", "") or ""
            out.append(i.FoundClo(code, i.DOMAINS.get(code[:1], ""), line, "", source))
        if len(out) > 1:
            return out
    return []


# --- Shares


def _share_pairs(rows: list[list[str]], source: str, turned: bool = False) -> list:
    if not _even(rows) or len(rows[0]) < 2:
        return []
    for skip in range(min(3, len(rows) - 1)):
        head = rows[skip - 1] if skip else [""] * len(rows[0])
        if any(i.OUTCOME_HEAD.search(h) or i.QUESTION_HEAD.search(h) or i.PLO_HEAD.search(h) for h in head):
            continue
        body = [(r, row) for r, row in enumerate(rows[skip:], skip + 1) if any(c.strip() for c in row) and not any(i.TOTAL_ROW.match(c.strip()) for c in row)]
        if len(body) > 2 and any(i._amount(c) == 100 for c in body[-1][1]):
            body.pop()  # it adds the others up, whatever it is called
        for share in reversed(range(1, len(rows[0]))):
            if i.HOUR_HEAD.search(head[share]) or not all(NUMBER.fullmatch(row[share].translate(i.LATIN)) for _, row in body):
                continue
            for name in range(share):
                found = [i.FoundAssessment(i._clean(row[name]), i._amount(row[share]), i._row(source, 1 if turned else r)) for r, row in body]
                if all(re.search(r"[^\W\d_]{2}", a.name) and len(a.name.split()) < 9 for a in found) and i._hundred(found) and any(ACTIVITY.search(a.name) for a in found):
                    return found
    return []


def _shares(blocks) -> list:
    for block in blocks:
        if block[0] == "t":
            rows, source = block[1:3]
            if found := _share_pairs(rows, source) or _even(rows) and _share_pairs([list(c) for c in zip(*rows, strict=True)], source, turned=True):
                return found
            continue
        text = i._clean(block[1]).translate(i.LATIN).rstrip(".")
        for start in (*reversed([m.end() for m in re.finditer(r"[:=]", text)]), 0):
            pieces = [i.SHARE_LINE.fullmatch(p) for p in re.split(r"\s*[,،;؛+]\s*(?:and\s+)?|(?<=\))\s+(?:and\s+|و)", text[start:])]
            found = [i.FoundAssessment(i._clean(m["name"]), i._plain(m["n"]), block[2]) for m in pieces if m]
            if len(found) == len(pieces) and i._hundred(found) and any(ACTIVITY.search(a.name) for a in found):
                return found
    return []


# --- Topics


def _turn(text: str) -> tuple[str, int] | None:
    """("week", 3) for "Week 3-4", ("", 3) for "3"."""
    m = COUNTED.match(plain(text))
    if not m or m.end() != len(plain(text)):
        return None
    if m["letter"]:
        return m["word"].strip().lower(), ord(m["letter"].lower()) - 96
    if m["said"]:
        return (m["word"] or "").strip().lower(), ORDER[i._clean(m["said"]).lower()]
    return (m["word"] or "").strip().lower(), min(int(m["n"]), int(m["to"] or m["n"]))


def _in_turn(cells: list[str]) -> bool:
    if all(re.search(r"[^\W\d_]|[/.]", c) and SOME_DATE.fullmatch(plain(c)) for c in cells):
        return True
    turns = [_turn(c) for c in cells]
    if None in turns:
        return False
    numbers = [t[1] for t in turns]
    return len({t[0] for t in turns}) == 1 and numbers[0] == 1 and numbers == sorted(set(numbers))


def _of_outcomes(rows: list[list[str]], skip: int, at: int) -> bool:
    """Whether column at holds the codes of outcomes: 1.1 and 2.1 have the form of dates too."""
    body = [row for row in rows[skip:] if any(c.strip() for c in row)]
    if not all(i.CODE.fullmatch(row[at].translate(i.DIGITS).strip()) for row in body) or any(i.TIME_HEAD.search(row[at]) or DATE_HEAD.search(plain(row[at])) for row in rows[:skip]):
        return False
    named = any(LEARN.search(plain(c)) or i.CLO_HEAD.fullmatch(i._clean(c)) for row in rows[:skip] for c in row)
    return named or any(sum(begins_with_verb(row[n]) for row in body) * 2 > len(body) for n in range(len(rows[0])) if n != at)


def _topic_column(rows: list[list[str]], source: str, strict: bool = False, named: bool = False) -> list:
    """The texts beside weeks, lectures or dates in their order. strict: only where the cells or the heading name weeks or dates.

    named: the line above says that topics follow, so bare numbers need no heading.
    """
    if not _even(rows) or len(rows[0]) < 2:
        return []
    for skip in range(min(3, len(rows) - 1)):
        head = [plain(h) for h in rows[skip - 1]] if skip else [""] * len(rows[0])
        body = [(r, row) for r, row in enumerate(rows[skip:], skip + 1) if any(c.strip() for c in row) and not any(i.TOTAL_ROW.match(c.strip()) for c in row)]
        if len(body) < 2 or any(i.MARK_SHARE.search(h) or i.QUESTION_HEAD.search(h) for h in head):
            continue
        for when in range(len(head) - 1):
            cells = [row[when] for _, row in body]
            if not _in_turn(cells) or _of_outcomes(rows, skip, when):
                continue
            t = None if SOME_DATE.fullmatch(plain(cells[0])) and re.search(r"[^\W\d_]|[/.]", cells[0]) and not re.match(r"\s*(?:week|day)", cells[0], re.IGNORECASE) else _turn(cells[0])
            bare = bool(t) and not t[0]
            word = t[0] if t else ""
            if LEARN.search(word) or strict and word and not WEEKLY.fullmatch(word) or bare and not skip and not named or strict and bare and not i.TIME_HEAD.search(rows[skip - 1][when]):
                continue
            fits = [at for at in range(len(head)) if at != when and all(re.search(r"[^\W\d_]{3}", row[at]) and not _turn(row[at]) and not PAGE.search(row[at]) for _, row in body)
                    and not DOING.search(head[at]) and not LEARN.search(head[at]) and not all(SOME_DATE.fullmatch(plain(row[at])) for _, row in body) and len({row[at] for _, row in body}) == len(body)]  # fmt: skip
            if bare and not skip:  # hours and books are numbered too
                fits = [at for at in fits if not any(re.search(r"\d", row[at]) for _, row in body)]
            if at := next((at for at in fits if i.TOPIC_LIKE.fullmatch(head[at]) or COVER.search(head[at])), fits[0] if fits else None):
                if not (bare and sum(begins_with_verb(row[at]) for _, row in body) * 2 > len(body)):
                    return [i.FoundTopic(i._title(row[at]), i._row(source, r)) for r, row in body]
    return []


def _is_topic(text: str) -> bool:
    return len(text.split()) < 11 and bool(re.search(r"[^\W\d_]{3}", text)) and not re.search(r"[:%=]", text) and not PAGE.search(text) and not _of_paper(text) and not begins_with_verb(text)


def _topic_lines(blocks) -> list:
    lines = [("", "", False) if b[0] == "t" else b[1:] for b in blocks]
    for n, (text, source, _) in enumerate(lines):  # "Lecture 1. Sensors", or "1: Sensors" under a title
        run, word = [], None
        for said, place, _ in lines[n:]:
            m = COUNTED.match(plain(said))
            rest = re.match(r"\s*[:.)\-–]\s*(?=\S)", plain(said)[m.end() :]) if m else None
            turn = _turn(m[0]) if rest else None
            if not turn or turn[1] <= (run[-1][0] if run else 0) or not run and turn[1] != 1 or word not in (None, turn[0]):
                break
            word = turn[0]
            whole = i._clean(said)
            run.append((turn[1], whole[i._same_place(whole, m.end() + rest.end()) :], place))
        titled = n and COVER.search(plain(lines[n - 1][0])) and len(lines[n - 1][0].split()) < 8
        if len(run) > 1 and (word or titled) and not i.CALLED.match(plain(text)) and all(_is_topic(t) for _, t, _ in run):
            return [i.FoundTopic(t, place) for _, t, place in run]
    for n, (text, source, _) in enumerate(lines):
        if not COVER.search(plain(text)):
            continue
        lead, _, rest = i._clean(text).partition(":")
        pieces = [p for p in re.split(r"\s*[;؛]\s*" if re.search("[;؛]", rest) else r"\s*[,،]\s*", rest.strip(" .")) if p]
        if len(lead.split()) < 6 and len(pieces) > 2 and all(_is_topic(p) for p in pieces):
            return [i.FoundTopic(p, source) for p in pieces]
        if rest or len(text.split()) > 7:
            continue
        out = []
        for said, place, signed in lines[n + 1 :]:
            if not _is_topic(_said(said)) or i.PLAN_TITLE.fullmatch(i._clean(said)) or out and signed != out[0][1]:
                break
            out.append((i.FoundTopic(_said(said), place), signed))
        if len(out) > 1 and not all(re.search(r"\s\d{1,3}$", t.text) for t, _ in out):  # pages
            return [t for t, _ in out]
    return []


# --- The course


def _code_in(text: str):
    return next((m for m in CODE.finditer(i._clean(text).translate(i.LATIN)) if not NO_CODE.match(m[0])), None)


def _course(blocks) -> dict:
    found: dict = {}
    for block in blocks[:14]:
        if block[0] == "t":
            labels = {plain(c).strip(" :") for row in block[1] for c in row}
            module = any(re.fullmatch(r"(?:module|unit)\s+(?:code|number|id|no\.?|#)", x, re.IGNORECASE) for x in labels)
            pairs = [("course" if module and re.fullmatch(r"\s*(?:module|unit)\s*:?\s*", row[n], re.IGNORECASE) else row[n], row[n + 1], i._row(block[2], r)) for r, row in enumerate(block[1], 1) for n in range(0, len(row) - 1, 2)]
        else:
            name, colon, value = i._clean(block[1]).partition(":")
            pairs = [(name, value, block[2])] if colon else []
        for name, value, source in pairs:
            name, value = plain(name).strip(" :"), i._clean(value)
            code = _code_in(value)
            if CODED.fullmatch(name) and code and code[0] == value.translate(i.LATIN):
                found.setdefault("code", i.Found(value, source))
            elif TITLED.fullmatch(name) and value and not all(LABEL_WORD.fullmatch(w) for w in value.split()) and len(value.split()) < 9 and not value.endswith(":"):
                if code and (left := value.replace(value[code.start() : code.end()], "").strip(" -–|,،/()")) and not re.search(r"\d", left):
                    found.setdefault("code", i.Found(code[0], source))
                    found.setdefault("title", i.Found(left, source))
                elif not code and not re.search(r"\d{2}", value):
                    found.setdefault("title", i.Found(value, source))
    above = ""
    if "code" not in found:
        top = [b for b in blocks[:6] if b[0] == "p" or b is blocks[0]]
        for text, source in [x for b in top for x in ([(b[1], b[2])] if b[0] == "p" else [(" | ".join(dict.fromkeys(row)), i._row(b[2], r)) for r, row in enumerate(b[1], 1)])]:
            text = re.sub(r"^(?:اسم|رمز|رقم|course|name|title|code|subject)\b[^:]{0,30}:\s*", "", i._clean(text), flags=re.IGNORECASE)
            block = (None, text, source)
            if len(text) > 110 or not (code := _code_in(text)):
                above = KIND.sub("", text) if 1 < len(text.split()) < 9 and not re.search(r"[:.\d|]", text) else ""
                continue
            around = [p.strip(" -–:|,،/()") for side in (text[code.end() :], text[: code.start()]) for p in re.split(r"[|•()،,]|\s[-–]\s", side)]
            names = [x for p in around if (x := KIND.sub("", p).strip()) and re.search(r"[^\W\d_]{3}", x) and not ASIDE.search(plain(re.sub(r"\s\d$", "", x))) and not all(LABEL_WORD.fullmatch(w) for w in x.split())]
            if names:
                found["code"], found["title"] = i.Found(code[0], block[2]), found.get("title") or i.Found(names[0].strip(), block[2])
                break
            if "title" in found or above and all(LABEL_WORD.fullmatch(w) for w in text[: code.start()].split()):  # the name stands in the line above
                found["code"], found["title"] = i.Found(code[0], block[2]), found.get("title") or i.Found(above, block[2])
                break
    for block in [b for b in blocks[:4] if b[0] == "p"]:  # "Plan of the course Physical Geography"
        text = i._clean(block[1])
        if "title" not in found and (m := KIND.match(text)) and ":" not in text and 0 < len(text[m.end() :].split()) < 7 and not ASIDE.search(plain(text)):
            found["title"] = i.Found(text[m.end() :], block[2])
    return found


def fill(blocks: list[tuple], course: dict, clos: list, assessments: list, topics: list) -> tuple[dict, list, list, list]:
    """What is still missing of each. blocks: ("p", text, place, numbered) and ("t", rows, place).

    Two of the three must be there, or one and the name of the course with its code, or the file is no course plan and nothing is added.
    """
    tables = [b for b in blocks if b[0] == "t"]
    if any(REPORT.search(plain(b[1])) for b in blocks[:12] if b[0] == "p") or any(REPORT.search(plain(c)) for b in tables for row in b[1][:3] for c in row):
        return {}, [], [], []
    before = {id(b): next((x[1] for x in reversed(blocks[:n]) if x[0] == "t" or x[1].strip()), "") for n, b in enumerate(blocks) if b[0] == "t"}
    promised = {k: isinstance(x, str) and bool(ABLE.search(plain(x)) or LEARN.search(plain(x)) and len(x.split()) < 9) for k, x in before.items()}
    covers = {k: isinstance(x, str) and bool(COVER.search(plain(x)) or LECTURED.search(plain(x))) and not BOOKS.search(plain(x)) and len(x.split()) < 9 for k, x in before.items()}
    more_clos = [] if clos else next((c for b in tables if (c := _outcome_column(b[1], b[2], promised[id(b)]))), []) or _outcome_lines(blocks)
    more_shares = [] if assessments else _shares(blocks)
    taken = {x.source for x in (*clos, *more_clos, *assessments, *more_shares)}
    left = [b for b in tables if not any(i._row(b[2], r) in taken for r in range(1, len(b[1]) + 1))]
    more_topics = [] if topics else next((t for b in left if (t := _topic_column(b[1], b[2], named=covers[id(b)]))), []) or _topic_lines(blocks)
    if sum(map(bool, (clos or more_clos, assessments or more_shares, topics or more_topics))) < 2 - ({"title", "code"} <= (named := _course(blocks)).keys() | course.keys()):
        return {}, [], [], []
    return {k: v for k, v in named.items() if k not in course}, more_clos, more_shares, more_topics
