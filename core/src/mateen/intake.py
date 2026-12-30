"""Read a course specification and question papers from Word, PDF and Excel files, by code alone.

Nothing is guessed: what is not found, or is found twice, stays empty for the instructor.
"""

import re
from string import ascii_lowercase
from dataclasses import dataclass, field, replace
from pathlib import Path

from docx import Document

from .files import TooLarge, check_size
from .model import InputError
from .office import BOOKS, book_as_document

LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٪", "01234567890123456789.%")
DIGITS = {**LATIN, **str.maketrans("أإآ", "ااا"), **dict.fromkeys(range(0x64B, 0x653))}  # for comparing only: "السؤال الاول" is found too
LABELS = {
    "course title": "title", "course name": "title", "اسم المقرر": "title", "عنوان المقرر": "title", "مسمى المقرر": "title", "اسم المادة": "title",
    "course code": "code", "رمز المقرر": "code", "رقم المقرر ورمزه": "code", "رمز المقرر ورقمه": "code", "رمز المادة": "code",
    "program": "program", "البرنامج الأكاديمي": "program", "البرنامج": "program",
    "department": "department", "القسم العلمي": "department", "القسم": "department",
    "college": "college", "الكلية": "college",
    "institution": "institution", "المؤسسة": "institution", "الجامعة": "institution",
}  # fmt: skip
STOPS = ("version", "last revision date", "رقم النسخة", "تاريخ آخر مراجعة", "نسخة التوصيف")  # end a value, not read
_NAMES = "|".join(re.escape(n) for n in sorted((*LABELS, *STOPS), key=len, reverse=True))
LABEL = re.compile(rf"(?:^|(?<=[\s•]))({_NAMES})\s*:", re.IGNORECASE)
# These words also stand elsewhere: they name the course only at the start of a line, before something short, and when nothing clearer does.
BRIEF = re.compile(r"\s*(course\s+(?:code|number|no\.?)\s*(?:and|&|/)\s*(?:title|name)|رمز المقرر\s*(?:و|/)\s*اسمه|رمزه|course\s+(?:title|name)\s*(?:and|&|/)\s*(?:code|number|no\.?)|اسم المقرر\s*(?:و|/)\s*(?:رمزه|رقمه|الرمز)|course\s+(?:number|no\.?)|course|المقرر|subject\s+(?:code|number|no\.?)|subject|رقم المقرر|الرمز والرقم|الرقم والرمز|الرمز|code)\s*:?\s*", re.IGNORECASE)
COURSE_CODE = re.compile(r"[^\W\d_]{2,6}\s*[-–]?\s*\d{2,4}[A-Za-z]?")
SLASHED = re.compile(rf"^(\s*(?:{_NAMES}|المقرر|الرمز|course))\s*/\s*(?!code|name|title|no|رمز|اسم|رقم)(?=\S)", re.IGNORECASE)  # "رمز المقرر/ ريض 251"
NAMES_IT = re.compile(r"(?:.{0,30}\s)?(?:syllabus|course|مقرر|المقرر)\s*[:\-–]\s*", re.IGNORECASE)  # "خطة تدريس مقرر: ..."
CODE_THEN_NAME = re.compile(r"([A-Z]{2,5}\s?-?\d{3,4}|[\u0621-\u064a]{2,4}\s\d{3,4})\s+([^\W\d_][^:.?؟\d]{3,60})")
NOT_A_NAME = re.compile(r"\d|section|semester|exam|quiz|test\b|شعبة|الشعبة|الفصل|اختبار", re.IGNORECASE)
NAME_AND_CODE = re.compile(rf"(?P<title>[^\W\d_].*?)\s*(?:[-–,،/|]\s*|[(\[]\s*)(?P<code>{COURSE_CODE.pattern})\s*[)\]]?|(?P<code2>{COURSE_CODE.pattern})\s*[-–:,،/|]\s*(?P<title2>.+)")
UNFILLED = re.compile(r"(enter|pick|choose|click|select) |اكتب|أدخل|اختر|[.…_\s]*$", re.IGNORECASE)
CODE = re.compile(r"(?:CLO\s*[-_]?\s*)?([123])\s*[.\-]\s*(\d+)", re.IGNORECASE)
LETTERED = re.compile(r"([KSVعمق])\s*[.\-]?\s*(\d{1,2})", re.IGNORECASE)  # K1, ع1
CLO_FRONT = re.compile(r"\s*(?:CLO\s*[-_#]?\s*\d{1,2}\s*[:.)\-–]?|\d{1,2}\s*[.)\-–])\s+(?=\S)", re.IGNORECASE)
IN_FRONT = re.compile(r"\s*((?:CLO\s*[-_]?\s*)?[123]\s*[.\-]\s*\d+|[KSVعمق]\d{1,2})\s*[:.)\-–]?\s+(?=\S)", re.IGNORECASE)
IN_WORDS = re.compile(r"^\s*(?:(?:أول|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر)[\u064b-\u0652]*ا[\u064b-\u0652]*|first(?:ly)?|second(?:ly)?|third(?:ly)?|fourth|fifth|sixth|finally)\s*[:.\-–,،]\s*(?:أن\s+(?=[يت]))?", re.IGNORECASE)
DOMAINS = {"1": "knowledge", "2": "skills", "3": "values"}
DOMAIN_TITLE = re.compile(r"(knowledge|skills|values|المعرفة|المهارات|القيم)\b", re.IGNORECASE)
OUTCOME_HEAD = re.compile(r"learning outcome|نواتج التعلم|مخرجات التعلم|ناتج التعلم|مخرج التعلم|مخرجات المقرر", re.IGNORECASE)
PLO_HEAD = re.compile(r"\bPLOs?\b|program|برنامج", re.IGNORECASE)
METHOD_HEAD = re.compile(r"assessment\s+(?:method|tool)|(?:طرق|أساليب|طرائق|طريقة|أدوات)\s+(?:التقييم|التقويم|القياس)", re.IGNORECASE)
METHOD_ONLY = re.compile(r"(?:assessments?|evaluation|التقييم|التقويم)", re.IGNORECASE)
TEACHING_HEAD = re.compile(r"teaching|strateg|استراتيجي", re.IGNORECASE)
LETTER_CODE = re.compile(r"[KSVعمق]\s*[.\-]?\s*\d(?:\.\d+)?(?:\s*[,،/]\s*[KSVعمق]\s*\d(?:\.\d+)?)*", re.IGNORECASE)
PLAN_TITLE = re.compile(
    r"(?:\d{1,2}\s*[.)\-]\s*)?(?:(?:course\s+|weekly\s+|tentative\s+)*(?:assessments?(?:\s+(?:methods?|plan))?|grading(?:\s+policy)?|grade\s+distribution|evaluation(?:\s+(?:scheme|methods?|plan|criteria))?|marks|topics?|contents?|schedule|references?|textbooks?|outline)"
    r"|(?:(?:توزيع|تقسيم)\s+الدرجات|(?:طرق\s+|أساليب\s+)?(?:التقييم|التقويم)|الدرجات|الموضوعات|المحاور|(?:محتوى|موضوعات|مفردات)\s+المقرر|الجدول(?:\s+\S+)?|المراجع))\s*:?", re.IGNORECASE)
PLO_CODE = re.compile(r"(?:PLO\s*[-_]?\s*)?[KSVCعمق]?\s*[.\-]?\s*\d(?:\s*[.\-]\s*\d+)?(?:\s*[,،/]\s*[KSVCعمق]?\d(?:\.\d+)?)*", re.IGNORECASE)
CLO_HEAD = re.compile(r"CLOs?(?:\s*(?:code|no\.?|#|number))?|رمز (?:المخرج|الناتج)", re.IGNORECASE)
DESCRIPTION_HEAD = re.compile(r"(?:CLO\s+)?(?:description|statement|text)|الوصف|النص", re.IGNORECASE)
PERCENT_HEAD = re.compile(r"percent|%|weight|النسبة|الوزن", re.IGNORECASE)
TIME_HEAD = re.compile(r"timing|week|توقيت|أسبوع", re.IGNORECASE)
TOPIC_HEAD = re.compile(r"(?:list\s+of\s+|course\s+)?topics?(?:\s+to\s+be\s+covered)?|(?:قائمة\s+)?(?:الموضوعات|المواضيع|الموضوع|موضوعات المقرر)", re.IGNORECASE)
TOPIC_LIKE = re.compile(rf"(?:{TOPIC_HEAD.pattern}|(?:course\s+)?contents?|subjects?|titles?|topics?\s+covered|units?|(?:ال)?عنوان|(?:ال)?وحد(?:ة|ات)|(?:lecture|weekly)\s+(?:topics?|contents?|titles?)|(?:ال)?محتوى(?:\s+المقرر)?|(?:ال)?(?:محور|محاور)|المفردات|مفردات المقرر)", re.IGNORECASE)
HOUR_HEAD = re.compile(r"hours?\b|weeks?\b|ساعات|الساعات|أسبوع|الأسابيع", re.IGNORECASE)
OTHER_PLAN = re.compile(r"assignment|homework|due\b|room|office|name|instructor|واجب|قاعة|اسم|موعد|تسليم", re.IGNORECASE)
WEEK_LINE = re.compile(r"(?:week|الأسبوع|أسبوع)\s*(\d{1,2})(?:\s*[-–]\s*\d{1,2})?\s*[:.\-–]\s*(\S.{2,100})", re.IGNORECASE)
WEEK_NAMED = re.compile(r"(?:الأسبوع|الاسبوع)\s+(\S+(?:\s+عشر)?)\s*[:\-–]\s*(\S.{2,100})")
UNIT_TITLE = re.compile(r"(?:ال)?(?:عنوان|اسم)\s+(?:الوحدة|المحاضرة|الدرس|الفصل)|(?:unit|chapter|module|lecture|session)\s+(?:title|name)", re.IGNORECASE)
DATE_HEAD = re.compile(r"dates?|sessions?|lectures?(?:\s*(?:#|no\.?|number))?|(?:ال)?(?:تاريخ|محاضرة|لقاء|جلسة)", re.IGNORECASE)
MARK_SHARE = re.compile(r"proportion|^out of$|percent|%|weight|\bmarks?\b|\bpoints?\b|\bscore|النسبة|الوزن|درج(?:ة|ات)", re.IGNORECASE)
ACTIVITY_LIKE = re.compile(r"assessment|activit|task|evaluation|^items?$|نشاط|أنشطة|التقييم|التقويم", re.IGNORECASE)
OUTCOMES_TITLE = re.compile(r"(?:\d+\s*[.)]\s*|[A-Zأ-ي]\s*[.)]\s*|(?:أولا|ثانيا|ثالثا|رابعا|خامسا|سادسا|سابعا)\s*[:.\-–]\s*)?(?:(?:course\s+|student\s+|intended\s+)*learning\s+outcomes?(?:\s*\([A-Z]{3,4}s?\))?|course\s+outcomes|(?:مخرجات|نواتج)\s+(?:ال)?تعلم(?:\s+(?:للمقرر|المقرر|المستهدفة|المتوقعة))?)\s*:?", re.IGNORECASE)
GOALS_TITLE = re.compile(r"(?:\d+\s*[.)]\s*)?(?:(?:course|learning)\s+)?objectives|(?:أهداف|اهداف)\s+(?:ال)?(?:مقرر|تعلم)|الأهداف", re.IGNORECASE)
OUTCOME_LINE = re.compile(r"\s*(?:CLO\s*[-_#]?\s*(?P<whole>\d{1,2})|(?P<code>[123]\s*[.\-]\s*\d+)|(?P<letter>[KSVعمق]\d{1,2})|\d{1,2}(?=\s*[.):\-])|[•▪●\-–*])\s*[:.)\-–]?\s+(?P<text>\S.*)", re.IGNORECASE | re.DOTALL)
DOMAIN_CELL = re.compile(r"(?:ال)?(?:معرف[ةه]|مهارات|قيم)|knowledge|skills?|values?", re.IGNORECASE)
GRADED = re.compile(r"\s*(?:grading|grades?|assessments?|evaluation|marks|(?:ال)?(?:تقويم|تقييم|درجات)|توزيع\s+(?:ال)?درجات)(?:\s+[^\W\d_]+){0,2}\s*:\s*", re.IGNORECASE)
SHARE_LINE = re.compile(r"\s*(?:[•▪●\-–*]\s*|\d{1,2}\s*[.)]\s*)?(?P<name>[^\W\d_][^:%\n]{1,58}?)\s*[:(\-–=\t ]\s*(?:%\s*)?(?P<n>\d+(?:\.\d+)?)\s*(?P<unit>%|marks?|points?|درج(?:ة|ات))?\s*[).]?\s*", re.IGNORECASE)
ACTIVITY_HEAD = re.compile(r"assessment|activit|task|أنشطة|التقييم|التقويم", re.IGNORECASE)
TOTAL_ROW = re.compile(r"(total|المجموع|الإجمالي|الاجمالي)\b", re.IGNORECASE)

ORDER = {w.replace("_", " "): n for words in (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen",
    "الاول الثاني الثالث الرابع الخامس السادس السابع الثامن التاسع العاشر الحادي_عشر الثاني_عشر الثالث_عشر الرابع_عشر الخامس_عشر",
    "الاولي الثانية الثالثة الرابعة الخامسة السادسة السابعة الثامنة التاسعة العاشرة",
    "الاولى", "first second third fourth fifth sixth seventh eighth ninth tenth",
) for n, w in enumerate(words.split(), 1)}  # fmt: skip
_WORDS = "|".join(w.replace(" ", r"\s+") for w in sorted(ORDER, key=len, reverse=True))
_NUMBER = rf"(?:(\d+)([a-zا-ي])?|({_WORDS}))(?!\w)"  # Q1, Q1a, السؤال الأول
NAMED = re.compile(rf"\s*(?:Q(?:uestion)?\s*(?:No)?\s*[.:#\-]?|السؤال\s*(?:رقم)?|س)\s*(?:[(\[]\s*(?=[^\W_]+(?:\s+عشر)?\s*[)\]]))?{_NUMBER}", re.IGNORECASE)
# Other names for a question. They count only in a paper that never says "question".
CALLED = re.compile(rf"\s*(?:(?P<what>problem|exercise|task|case|\#|سؤال|الحالة|المسألة|المساله|المسالة|مسالة|التمرين|تمرين|المهمة)\s*(?:no\.?|رقم)?\s*[.:#\-]?\s*[(\[]?\s*(?:{_NUMBER}|(?P<roman>i{{1,3}}|iv|vi{{0,3}}|ix|x)(?!\w)|(?P<capital>(?-i:[A-H]))(?!\w))"
                    r"|(?P<ranked>\d{1,2})(?:st|nd|rd|th)\s+(?:question|problem)(?!\w)|(?P<nth>first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(?P<asked>question|problem))(?!\w)", re.IGNORECASE)
COUNTED = re.compile(CALLED.pattern.replace(CALLED.pattern.split("(?P<what>")[1].split(")")[0], r"[^\W\d_]{3,}"), re.IGNORECASE)
# A bare number of any kind. It counts only in a paper with no other way of numbering, one after another and with marks.
BARE_START = re.compile(rf"\s*(?:(?P<figure>\d{{1,2}})\s*/|[(\[]\s*(?P<closed>\d{{1,2}})\s*[)\]]|(?P<roman>i{{1,3}}|iv|vi{{0,3}}|ix|x)\s*[.):\-]"
                        rf"|(?P<word>{_WORDS})\s*[.):\-–]|(?P<nth>اولا|ثانيا|ثالثا|رابعا|خامسا|سادسا|سابعا|ثامنا)\s*[:.)\-–/])\s*(?=\S)", re.IGNORECASE)
PLAIN = re.compile(r"\s*(\d{1,2})\s*[.):\-]\s*(?=\D)")
# "5 points in the plane" and "30 درجة مئوية" are not marks: these words count only before a bracket, a colon or the line's end.
_UNIT = r"(?:marks?(?!\w)|(?:points?|pts?|درج(?:ة|ه|ات)|علام(?:ة|ات))(?=\s*(?:[)\]:]|\.?\s*$))|نق(?:اط|طة|طه|طتان)(?=\s*[)\]:]))"
MARKS = re.compile(rf"(?<![\d./])(\d+(?:\.\d+)?)\s*{_UNIT}|(?<!\w)(?:marks?|points?|الدرجة)\s*[:=]\s*(\d+(?:\.\d+)?)(?![\d./])",
                   re.IGNORECASE | re.MULTILINE)  # fmt: skip
HALVES = {"¼": ".25", "½": ".5", "¾": ".75"}
_NAMED_NUMBERS = {"ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9, "عشر": 10, "عشرون": 20, "عشرين": 20,
                  "ثلاثون": 30, "ثلاثين": 30, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                  "twelve": 12, "fifteen": 15, "twenty": 20, "one": 1, "two": 2}  # fmt: skip
NUMBER_WORDS = re.compile(rf"(?<!\w)({'|'.join(sorted(_NAMED_NUMBERS, key=len, reverse=True))})(\s+عشرة)?\s+(?={_UNIT})", re.IGNORECASE)
SCORE_BOX = re.compile(r"(?:_{2,}|\.{3,}|…+|[(\[]\s*|\s{2,})\s*/\s*(\d+(?:\.\d+)?)\s*[)\]]?\s*$", re.MULTILINE)  # "____/5", "(  /5)"
_SPLIT = r"[ \t)(\[\]/|\-]*"
SAID_TWICE = re.compile(rf"(\d+(?:\.\d+)?)(\s*{_UNIT}){_SPLIT}(?<!\d)\1\s*{_UNIT}", re.IGNORECASE | re.MULTILINE)  # "5 marks / 5 درجات"
_ANY = r"(?:question|item|statement|point|one|part|answer|سؤال|فقرة|عبارة|اجابة|بند)"
EACH = re.compile(rf"(\d+(?:\.\d+)?)\s*(?:marks?|points?|pts?|درج(?:ة|ه|ات)|علام(?:ة|ات))\s*(?:(?:for|per)\s+)?(?:each|per\s+{_ANY}|لكل\s+{_ANY})"
                  rf"|(?:each\s+{_ANY}|لكل\s+{_ANY})\s*(?:is|has|carries|=|:|is worth)?\s*(\d+(?:\.\d+)?)\s*(?:marks?|points?|درج|علام)", re.IGNORECASE)  # fmt: skip
SECTION = re.compile(r"\s*(?:section|part|القسم|الجزء)\s+\w+|\s*(?:اولا|ثانيا|ثالثا|رابعا|خامسا|سادسا)\s*[:.)\-–]", re.IGNORECASE)
CHOICE = "Students may leave out some questions of this paper. Type the marks that count beside its assessment."
_COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "سؤال": 1, "سؤالين": 2,
          "ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9, "عشر": 10}  # fmt: skip
SOME = re.compile(
    r"\b(?P<verb>answer|attempt|solve|choose)\s+(?P<any>any\s+|only\s+)?(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b(?:\s*\(\d+\))?"
    r"(?P<noun>\s+(?:(?:full|complete|essay|other)\s+)?(?:questions?|problems?)\b|(?=\s+(?:out\s+)?(?:of|from)\s+(?:the\s+)?(?:following\s+)?(?:\w+\s+)?(?:questions|problems)\b))?(?P<of>\s+(?:only|(?:out\s+)?of|from)\b)?"
    r"|(?<!\w)(?P<verb2>اجب|اجيبي|اجيبوا|جاوب|حل|اختر|اختاري)\s+(?:(?:عن|على|علي)\s+)?(?P<any2>اي\s+)?"
    r"(?:(?P<n2>\d+|(?:ثلاث|اربع|خمس|ست|سبع|ثمان|ثماني|تسع|عشر)ه?)(?P<noun2>\s+اسئله|(?=\s+من\s+(?:هذه\s+)?الاسئله))?|(?P<few>سؤالين|سؤال)(?:\s+واحد)?)(?!\w)(?P<of2>\s+(?:فقط|من)(?!\w))?",
    re.IGNORECASE,
)


def _lets_choose(text: str, questions: int, inside: bool) -> bool:
    """The paper asks for some of its questions. inside: a line between the questions, where the words must be plainer."""
    folded = re.sub(r"[\u064b-\u0652\u0640]", "", text.translate(DIGITS)).translate(str.maketrans("أإآة", "اااه"))
    for m in SOME.finditer(folded):
        said = (m["n"] or m["n2"] or m["few"]).lower().removesuffix("ه")
        noun = any(m[g] is not None for g in ("noun", "noun2", "few"))
        some = m["any"] or m["any2"] or m["of"] or m["of2"]
        if not noun and (inside or (m["verb"] or m["verb2"]).lower() in ("choose", "اختر", "اختاري")):
            continue  # "Choose one of the following answers" is said of every question
        if some or noun and not inside and (int(said) if said.isdigit() else _COUNT[said]) < questions:
            return True
    return False


LEAD = re.compile(rf"^\s*[(\[]\s*\d+(?:\.\d+)?\s*{_UNIT}\s*[)\]]\s*", re.IGNORECASE)  # "(6 marks) Q1. ..."
MARK_WORDS = re.compile(r"(?<=[(\[])\s*(?:(درجت[اي]ن|علامت[اي]ن)|(?:درجة|علامة)\s+واحدة)\s*(?=[)\]])")  # "(درجتان)"
MARKED_CLO = re.compile(r"(?:CLOs?|مخرج|ناتج)(?:\s*التعلم)?\s*[:#_\-]?\s*((?:\d+\.\d+[\s,،&]*)+)", re.IGNORECASE)
QUESTION_HEAD = re.compile(r"question|السؤال|الأسئلة", re.IGNORECASE)
TEXT_HEAD = re.compile(r"(?:question\s+)?(?:text|statement|wording)|(?:ال)?نص(?:\s+\S+)?|المطلوب", re.IGNORECASE)
PART_HEAD = re.compile(r"(?:sub)?-?parts?|الفرع|الفقرة|الجزء", re.IGNORECASE)
FORM_HEAD = re.compile(r"criteri|task|description|element|component|البند|المعيار|الوصف|المهمة|المهارة|العنصر", re.IGNORECASE)
BARE = re.compile(r"[(\[]\s*(\d+(?:\.\d+)?)\s*[)\]]\s*$", re.MULTILINE)  # "(6)" at the end of a line
PART = re.compile(  # "a)", "(ii)", "ب-" and "أ/ "
    r"\s*[(\[]?\s*(?:viii|vii|vi|iv|v|iii|ii|i|[a-h]|هـ|[أابجدهو])\s*(?:[).\-\]]\s*|/\s+)(?=\w)", re.IGNORECASE)
EXAM_HEAD = re.compile(r"(?:assessment|exam|test|activity)(?:\s+(?:name|activity))?|(?:اسم\s+)?(?:الاختبار|التقييم|التقويم|النشاط)", re.IGNORECASE)  # which exam each question is in
MARK_HEAD = re.compile(r"mark|point|درجة|الدرجات", re.IGNORECASE)
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4"}  # "Assignment II" is Assignment 2
GENERIC = {"exam", "exams", "examination", "test", "tests", "group", "written", "the", "اختبار", "امتحان", "اختبارات"}


@dataclass(frozen=True)
class Found:
    value: str
    source: str


@dataclass(frozen=True)
class FoundClo:
    code: str
    domain: str
    text: str
    plo: str
    source: str
    methods: str = ""  # the cell that says which assessments measure it, as written


@dataclass(frozen=True)
class FoundAssessment:
    name: str
    weight: int | float | None
    source: str


@dataclass(frozen=True)
class FoundTopic:
    text: str
    source: str


@dataclass(frozen=True)
class Specification:
    course: dict[str, Found]
    clos: list[FoundClo]
    assessments: list[FoundAssessment]
    topics: list[FoundTopic] = field(default_factory=list)
    listed: bool = False  # the outcomes stand in lines, not in a table


@dataclass(frozen=True)
class Question:
    label: str
    assessment: str
    marks: int | float | None
    text: str
    source: str
    codes: tuple[str, ...] = ()  # outcomes written on the paper itself
    outcome: str = ""
    note: str = ""


# --- Word file to paragraphs and tables. python-docx skips text inside form fields and text boxes.


def _name(element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _value(element, name: str) -> str | None:
    return next((v for k, v in element.attrib.items() if k.endswith("}" + name)), None)


def _child(element, *path: str):
    for step in path:
        element = next((c for c in element if _name(c) == step), None)
        if element is None:
            return None
    return element


def _hidden(run) -> bool:
    """Text that the instructor does not see on the page: hidden, tiny, or white outside a table, whose headings may be white."""
    how = _child(run, "rPr") if _name(run) == "r" else None
    if how is None:
        return False
    hidden, size, color = (_child(how, n) for n in ("vanish", "sz", "color"))
    white = color is not None and (_value(color, "val") or "").upper() == "FFFFFF"
    return (
        (hidden is not None and _value(hidden, "val") not in ("0", "false"))
        or (size is not None and (_value(size, "val") or "99").isdigit() and int(_value(size, "val") or 99) <= 6)
        or (white and not any(_name(a) == "tc" for a in run.iterancestors()))
    )


def _text(element) -> str:
    out = []
    for c in element:
        name = _name(c)
        if _hidden(c):
            continue
        if name == "t":
            out.append(c.text or "")
        elif name in ("tab", "br", "cr"):
            out.append("\t" if name == "tab" else "\n")
        elif name not in ("del", "Fallback", "txbxContent", "pPr", "rPr"):
            out.append(_text(c))
    return "".join(out)


def _boxes(element):
    for c in element:
        if _name(c) == "txbxContent":
            yield c
        elif _name(c) != "Fallback":
            yield from _boxes(c)


def _blocks(parent):
    for c in parent:
        name = _name(c)
        if name in ("p", "tbl"):
            yield name, c
            if name == "p":
                for box in _boxes(c):
                    yield from _blocks(box)
        elif name in ("sdt", "sdtContent", "ins", "customXml"):
            yield from _blocks(c)


def _inside(element, wanted: str):
    """Rows of a table or cells of a row, also when a form field wraps them."""
    for c in element:
        if _name(c) == wanted:
            yield c
        elif _name(c) in ("sdt", "sdtContent", "ins", "customXml"):
            yield from _inside(c, wanted)


def _cell(tc) -> str:
    parts = []
    for kind, block in _blocks(tc):
        parts.append(_text(block) if kind == "p" else "\n".join(" | ".join(r) for r in _rows(block)))
    return "\n".join(parts).strip()


def _rows(tbl) -> list[list[str]]:
    rows: list[list[str]] = []
    for tr in _inside(tbl, "tr"):
        row: list[str] = []
        for tc in _inside(tr, "tc"):
            text = _cell(tc)
            merge = _child(tc, "tcPr", "vMerge")
            if merge is not None and _value(merge, "val") != "restart" and rows and len(row) < len(rows[-1]):
                text = rows[-1][len(row)]  # the lower part of a tall cell
            span = _child(tc, "tcPr", "gridSpan")
            row += [text] * int((span is not None and _value(span, "val")) or 1)
        rows.append(row)
    return rows


def _open(path: Path):
    path = Path(path)
    if path.suffix.lower() in BOOKS:
        try:
            return book_as_document(path, _begins_table)
        except TooLarge:
            raise InputError([f"{path.name}: the file is too large."]) from None
        except Exception:  # openpyxl raises many types for damaged files
            raise InputError([f"{path.name}: the file cannot be opened. Save it in Excel as .xlsx and try again."]) from None
    if path.suffix.lower() not in (".docx", ".pdf"):
        raise InputError([f"{path.name}: open the file in Word and save it as .docx."])
    if path.suffix.lower() == ".pdf":
        from .pdf import Unreadable, read_pdf  # only when needed: it takes a while to load

        try:
            return read_pdf(path)
        except Unreadable as e:
            raise InputError([f"{path.name}: {e}. Open the original in Word and choose that."]) from None
        except OSError:
            raise InputError([f"{path.name}: the file cannot be opened."]) from None
    try:
        check_size(path)
        return Document(str(path))
    except TooLarge:
        raise InputError([f"{path.name}: the file is too large."]) from None
    except Exception:  # python-docx and lxml raise many types for damaged files
        raise InputError([f"{path.name}: the file cannot be opened as a Word file."]) from None


def _at(path: Path, block, place: str) -> str:
    """Where a block stands. A PDF has pages, and its paragraphs cannot be counted by eye. Excel has sheets and rows."""
    if (sheet := block.get("sheet")) is not None:
        return f"{path.name}, sheet {sheet}, row {block.get('row')}"
    page = block.get("page")
    if page is None:
        return f"{path.name}, {place}"
    return f"{path.name}, page {page}" + ("" if place.startswith("paragraph") else f", {place}")


# --- The specification


def _clean(text: str) -> str:
    return " ".join(text.split())


def _identity(text: str) -> list[tuple[str, str]]:
    found = list(LABEL.finditer(text))
    ends = [m.start() for m in found[1:]] + [len(text)]
    out = []
    for m, end in zip(found, ends):
        value = re.split(r"[\t\n]|\s{3,}(?=[^\s:]{2,20}(?:\s[^\s:]{2,20})?\s*:)", text[m.end() : end].strip(), maxsplit=1)[0].strip()
        if m[1].lower() in LABELS:
            out.append((LABELS[m[1].lower()], value))
    return out


def _amount(text: str) -> int | float | None:
    numbers = re.findall(r"\d+(?:\.\d+)?", text.translate(DIGITS))
    return _plain(numbers[0]) if len(numbers) == 1 else None


def _plain(number: str) -> int | float:
    return float(number) if "." in number and float(number) % 1 else int(float(number))


def _row(source: str, r: int) -> str:
    """Row r of the table at source. In Excel the row is that of the sheet."""
    sheet = re.fullmatch(r"(.+, sheet .+, row )(\d+)", source, re.DOTALL)
    return f"{sheet[1]}{int(sheet[2]) + r - 1}" if sheet else f"{source}, row {r}"


def _begins_table(row: list[str]) -> bool:
    """The headings of the outcomes or of the assessments."""
    outcomes = any(OUTCOME_HEAD.search(h) and not PLO_HEAD.search(h) for h in row) and any(PLO_HEAD.search(h) for h in row)
    shares = [h for h in row if PERCENT_HEAD.search(h) and len(h) < 60 and not re.search(r"\d", h)]
    return outcomes or _topic_columns(row) is not None or bool(shares) and any(ACTIVITY_HEAD.search(h) and h not in shares for h in row)


def _topic_columns(row: list[str], called: re.Pattern = TOPIC_HEAD) -> int | None:
    """Where the topics stand, in a row of headings that also has their hours or weeks. called: how they may be headed."""
    at = next((i for i, h in enumerate(row) if called.fullmatch(_clean(h).rstrip(" :"))), None)
    when = called is TOPIC_LIKE and any(re.fullmatch(r"\s*wks?\.?\s*", h, re.IGNORECASE) for h in row) or any(HOUR_HEAD.search(h) and len(h) < 60 or called is TOPIC_LIKE and DATE_HEAD.fullmatch(_clean(h)) for i, h in enumerate(row) if i != at)
    return at if at is not None and when else None


def _title(text: str) -> str:
    """The name of a topic without the details under it. A name that a narrow column broke goes on in small letters, or after a comma or "and"."""
    first, *rest = [_clean(line) for line in text.split("\n") if line.strip()] or [""]
    for line in rest:
        if not (line[0].islower() or re.search(r"(?:[,&،]|\b(?:and|or|of|the|to|in))$", first)):
            break
        first += f" {line}"
    return first


def _topic_rows(rows: list[list[str]], source: str, called: re.Pattern = TOPIC_HEAD) -> list[FoundTopic]:
    for n, head in enumerate(rows[:3]):
        if (at := _topic_columns(head, called)) is not None:
            break
    else:
        return []
    return [
        FoundTopic(_title(row[at]), _row(source, r))
        for r, row in enumerate(rows[n + 1 :], n + 2)
        if len(row) > at and re.search(r"[^\W\d_]", row[at]) and not any(TOTAL_ROW.fullmatch(_clean(c).rstrip(" :")) for c in row)
    ]


def _same_place(text: str, end: int) -> int:
    """Where the first letters of the text for comparing end in the text itself, which also has vowel marks."""
    return next(n for n in range(end, len(text) + 1) if len(text[:n].translate(DIGITS)) >= end)


def _code_of(cell: str, domain: str) -> str:
    """1.1 for 1.1, 1-1, K1 or ع1. domain: the number of the title above, which decides when it is there."""
    cell = cell.translate(DIGITS).strip()
    if m := CODE.fullmatch(cell):
        return f"{m[1]}.{m[2]}"
    if m := LETTERED.fullmatch(cell):
        return f"{domain or {'k': 1, 's': 2, 'v': 3, 'ع': 1, 'م': 2, 'ق': 3}[m[1].lower()]}.{int(m[2])}"
    return ""


def _domain_of(row: list[str]) -> str:
    """1, 2 or 3 for a row that holds nothing but the title of a domain."""
    said = {_clean(c) for c in row if re.search(r"[^\W\d_]", c)}
    title = DOMAIN_TITLE.match(said.pop()) if len(said) == 1 else None
    return str({"k": 1, "s": 2, "v": 3, "المعرفة": 1, "المهارات": 2, "القيم": 3}[title[1] if title[1][0] > "z" else title[1][0].lower()]) if title else ""


def _clo_heads(head: list[str]) -> tuple[list[int], list[int]]:
    texts = [i for i, h in enumerate(head) if OUTCOME_HEAD.search(h) and not PLO_HEAD.search(h)]
    plos = [i for i, h in enumerate(head) if PLO_HEAD.search(h)]
    if plos and not texts and any(CLO_HEAD.fullmatch(_clean(h)) for h in head):
        texts = [i for i, h in enumerate(head) if DESCRIPTION_HEAD.fullmatch(_clean(h))]
    return texts, plos


def _codes_and_texts(rows: list[list[str]], source: str, domain: str = "") -> list[FoundClo]:
    """A table without headings: titles of the domains, and under each its codes and outcomes."""
    out, titles = [], bool(domain)
    for r, row in enumerate(rows, 1):
        if found := _domain_of(row):
            domain, titles = found, titles + 1
            continue
        if not domain or len(row) < 2 or not (code := _code_of(row[0], domain)) or len(row[1].split()) < 2:
            return []
        out.append(FoundClo(code, DOMAINS[code[0]], _clean(row[1]), _clean(row[2]) if len(row) > 2 and PLO_CODE.fullmatch(_clean(row[2]).translate(DIGITS)) else "", _row(source, r)))
    return out if titles and len(out) > 1 else []


def _clo_rows(rows: list[list[str]], source: str) -> list[FoundClo]:
    if bare := _codes_and_texts(rows, source):
        return bare
    for n, head in enumerate(rows[:3]):
        texts, plos = _clo_heads(head)
        if not plos and not any(QUESTION_HEAD.search(h) or MARK_HEAD.search(h) for h in head):  # a column of codes such as K1 and S2, whatever its heading, after the text
            body = [r for r in rows[n + 1 :] if len(r) == len(head) and not _domain_of(r)]
            plos = [i for i in range((texts or [0])[-1] + 1, len(head)) if len(body) > 1 and all(LETTER_CODE.fullmatch(_clean(r[i])) for r in body)][:1]
        if plos and not texts and len(rows) > n + 2:  # what stands beside the codes of the program
            body = [r for r in rows[n + 1 :] if len(r) == len(head) and not _domain_of(r)]
            if len(body) > 1 and len({tuple(r[: plos[0]][-1:]) for r in body}) == len(body) and all(PLO_CODE.fullmatch(_clean(r[plos[0]]).translate(DIGITS)) for r in body):
                texts = [i for i in range(len(head)) if i < plos[0] and not METHOD_HEAD.search(head[i]) and not TEACHING_HEAD.search(head[i])
                         and all(len(r[i].split()) > 1 for r in body) and sum(len(r[i].split()) for r in body) >= 3 * len(body)][:1]  # fmt: skip
        how = next((i for i, h in enumerate(head) if METHOD_HEAD.search(h)), None)
        if how is None:
            how = next((i for i, h in enumerate(head) if METHOD_ONLY.fullmatch(_clean(h))), None)
        if texts and plos and (len(set(head)) > 2 or len(set(head)) == 2 and all(PLO_CODE.fullmatch(_clean(r[plos[0]]).translate(DIGITS)) for r in rows[n + 1 :] if len(r) == len(head) and not _domain_of(r))):
            break
        if texts and how is not None and how > texts[-1] and len(rows) > n + 2 and all(
                CLO_FRONT.match(r[texts[-1]].translate(LATIN)) or IN_FRONT.match(r[texts[-1]].translate(DIGITS)) for r in rows[n + 1 :] if len(r) > texts[-1] and not _domain_of(r)):  # fmt: skip
            break  # each outcome begins with its code
        body = [r for r in rows[n + 1 :] if len(r) == len(head) and any(c.strip() for c in r)]
        if texts and len(body) > 1 and any(all(DOMAIN_CELL.fullmatch(_clean(r[i])) for r in body) for i in range(len(head)) if i != texts[-1]):
            break  # each outcome has its domain beside it
        if texts and how is not None and any(TEACHING_HEAD.search(h) for h in head):  # a plan that does not name the program's outcomes
            break
    else:
        return []
    at, out, domain = texts[-1], [], ""  # the last one: "Outcome code" may stand before "Outcome"
    plo = plos[0] if plos else None
    for r, row in enumerate(rows[n + 1 :], n + 2):
        domain = _domain_of(row) or domain
        if len(row) <= max(at, plo or 0) or len(set(row)) == 1:
            continue  # a merged title of a domain, or an empty line
        codes = [code for c in row[: at + 1] if (code := _code_of(c, domain))]
        text = _clean(row[at])
        if not codes and (front := IN_FRONT.match(text.translate(DIGITS))) and (code := _code_of(front[1], domain)):
            codes, text = [code], text[_same_place(text, front.end()) :]
        elif not codes and (front := CLO_FRONT.match(text.translate(LATIN))):
            text = text[front.end() :]
        named = plo is not None and row[plo].strip()
        if not codes and _domain_of(row):
            continue
        if not text or (codes and codes[0].endswith(".0")) or (not named and DOMAIN_TITLE.match(text) and not codes):
            continue
        code = codes[0] if codes else ""
        out.append(FoundClo(code, DOMAINS.get(code[:1], ""), text, _clean(row[plo]) if plo is not None else "", _row(source, r),
                            row[how].strip() if how is not None and how < len(row) else ""))  # fmt: skip
    if not (plos and PLO_HEAD.search(head[plos[0]]) and OUTCOME_HEAD.search(head[at])) and len({c.text for c in out}) < len(out):
        return []  # questions or marks, each with its outcome
    return out


def _assessment_rows(rows: list[list[str]], source: str, wide: bool = False) -> list[FoundAssessment]:
    """wide: under other headings, such as Item and Marks. They count only when they add up to a hundred."""
    of, what = (MARK_SHARE, ACTIVITY_LIKE) if wide else (PERCENT_HEAD, ACTIVITY_HEAD)
    for n, head in enumerate(rows[:3]):
        if wide and any(OUTCOME_HEAD.search(h) or QUESTION_HEAD.search(h) for h in head):
            continue
        share = [i for i, h in enumerate(head) if of.search(h) and not re.fullmatch(r"[\d\s.%()]+", h.translate(LATIN))]
        names = [i for i, h in enumerate(head) if what.search(_clean(h)) and not TIME_HEAD.search(h) and i not in share]
        if share and names:
            break
    else:
        return []
    names = _apart(rows[n + 1 :], names[0], share[0])
    out = []
    for r, row in enumerate(rows[n + 1 :], n + 2):
        if len(row) <= max(share[0], names):
            continue
        name = _clean(row[names])
        if name and not any(TOTAL_ROW.match(c.strip()) for c in row):
            out.append(FoundAssessment(name, _amount(row[share[0]]), _row(source, r)))
    if wide and _hundred(out[:-1]) and out[-1].weight == 100:  # a last row that adds them up, whatever it is called
        out.pop()
    return out if not wide or _hundred(out) else []


def _apart(body: list[list[str]], at: int, share: int) -> int:
    """The column that tells the activities apart, when the one that names them says "Course work" for several."""
    body = [r for r in body if len(r) > max(at, share) and any(r) and not any(TOTAL_ROW.match(c.strip()) for c in r)]
    if len({_clean(r[at]) for r in body}) == len(body):
        return at
    others = [i for i in range(at + 1, min(map(len, body))) if i != share and all(re.search(r"[^\W\d_]{2}", r[i]) for r in body) and len({_clean(r[i]) for r in body}) == len(body)]
    return others[0] if others else at


def _shares_in(rows: list[list[str]], source: str) -> list[FoundAssessment]:
    """Any table with names beside numbers that make a hundred, unless its headings say that they are something else."""
    if len(rows) < 2 or any(OUTCOME_HEAD.search(c) or QUESTION_HEAD.search(c) or PLO_HEAD.search(c) for c in rows[0]):
        return []
    if len(rows) == 2 and len(rows[0]) == len(rows[1]) > 1:  # the names stand in one row, the shares in the next
        pairs = list(zip(*rows, strict=True))
        titled = MARK_SHARE.search(rows[1][0]) and _amount(rows[1][0]) is None  # "Marks | 40 | 60"
        named = [(_clean(a), _amount(b)) for a, b in pairs[bool(titled) :] if not TOTAL_ROW.match(_clean(a))]
        found = [FoundAssessment(a, b, _row(source, 2)) for a, b in named if re.search(r"[^\W\d_]{2}", a)]
        return found if len(found) == len(named) and _hundred(found) else []
    head, wide = rows[0], len(rows[0])
    body = [r for r in rows[1:] if len(r) == wide and any(c.strip() for c in r) and not any(TOTAL_ROW.match(c.strip()) for c in r)]
    for i in reversed(range(1, wide)):
        percent = all("%" in r[i].translate(LATIN) for r in body)
        if not percent and not MARK_SHARE.search(head[i]) or HOUR_HEAD.search(head[i]):
            continue
        name = next((n for n in range(i) if all(re.search(r"[^\W\d_]{2}", r[n]) and len(r[n].split()) < 9 for r in body) and not TIME_HEAD.search(head[n])
                     and len({_clean(r[n]) for r in body}) == len(body)), None)  # fmt: skip
        if name is not None:
            found = [FoundAssessment(_clean(r[name]), _amount(r[i]), _row(source, rows.index(r) + 1)) for r in body]
            if _hundred(found):
                return found
    return []


def _plan_in(rows: list[list[str]], source: str) -> list[FoundTopic]:
    """A table of weeks 1, 2, 3 or of hours, with one column of texts beside them."""
    if len(rows) < 3 or any(OUTCOME_HEAD.search(h) or PLO_HEAD.search(h) or QUESTION_HEAD.search(h) or MARK_SHARE.search(h) or OTHER_PLAN.search(h) and not UNIT_TITLE.fullmatch(_clean(h)) for h in rows[0]):
        return []
    body = [(r, row) for r, row in enumerate(rows[1:], 2) if len(row) == len(rows[0]) and not any(TOTAL_ROW.match(c.strip()) for c in row)]
    counts = [[_amount(re.split(r"\s*[-–]\s*", row[i])[0]) for _, row in body] for i in range(len(rows[0]))]
    weeks = any(HOUR_HEAD.search(h) and None not in c and c == sorted(set(c)) and c[0] == 1 for h, c in zip(rows[0], counts, strict=True))
    hours = any(re.search(r"hours?\b|ساعات", h, re.IGNORECASE) and None not in c for h, c in zip(rows[0], counts, strict=True)) and any(c == list(range(1, len(c) + 1)) for c in counts)
    texts = [i for i, h in enumerate(rows[0]) if not re.fullmatch(r"dates?|(?:ال)?تاريخ", _clean(h), re.IGNORECASE) and all(re.search(r"[^\W\d_]{3}", row[i]) for _, row in body)]
    counted = any(c == list(range(1, len(c) + 1)) for c in counts)
    named = [i for i in texts if TOPIC_HEAD.fullmatch(_clean(rows[0][i])) or DATE_HEAD.fullmatch(_clean(rows[0][i])) or UNIT_TITLE.fullmatch(_clean(rows[0][i]))]  # "Lecture" beside "Lab"
    weeks = weeks or counted and any(all(re.match(r"\s*(?:week|(?:ال)?أسبوع)\b", row[i], re.IGNORECASE) for _, row in body) for i in range(len(rows[0])))
    texts = [i for i in texts if not re.match(r"\s*(?:week|(?:ال)?أسبوع)\b", body[0][1][i], re.IGNORECASE)] if body else []
    at = texts[0] if len(texts) == 1 and (weeks or hours) else named[0] if named and named[0] in texts and (weeks or counted) else None
    return [FoundTopic(_title(row[at]), _row(source, r)) for r, row in body] if at is not None and len(body) > 1 else []


def _unsigned(lines: list[tuple[str, str, bool]], start: int, last: bool = False) -> list[tuple[str, str, bool]]:
    """The lines after a title. Those without a number or a point count as signed when another title of the plan ends them: Excel does not keep the signs.
    last: also when the file ends after them."""
    first = start + (start < len(lines) and lines[start][0].rstrip().endswith(":"))
    end = next((n for n in range(first, len(lines)) if lines[n][0] == "|" or PLAN_TITLE.fullmatch(_clean(lines[n][0]))), None)
    own = lines[first:end]
    if end is None and last and all(len(x[0].split()) < 9 for x in own):
        end = len(lines)
    if end is None or end < len(lines) and lines[end][0] == "|" or not 2 <= len(own) <= 20 or any(x[2] or OUTCOME_LINE.fullmatch(x[0].strip()) or len(x[0]) > 160 or re.search(r"\d\s*%", x[0].translate(LATIN)) or x[0].rstrip().endswith((".", ":")) for x in own):
        return lines[start:]
    return [*lines[start:first], *((text, source, True) for text, source, _ in own), *lines[end:]]


def _listed_topics(lines: list[tuple[str, str, bool]]) -> list[FoundTopic]:
    """The numbered lines under a title such as "Topics", or lines such as "Week 1: Shock"."""
    weeks = [(m, source) for text, source, _ in lines if (m := WEEK_LINE.fullmatch(_clean(text).translate(LATIN)))]
    if len(weeks) > 1 and [int(m[1]) for m, _ in weeks] == sorted({int(m[1]) for m, _ in weeks}) and int(weeks[0][0][1]) == 1:
        return [FoundTopic(m[2], source) for m, source in weeks]
    named = [(m, source) for text, source, _ in lines if (m := WEEK_NAMED.fullmatch(_clean(text))) and _clean(m[1].translate(DIGITS)) in ORDER]
    if len(named) > 1 and [ORDER[_clean(m[1].translate(DIGITS))] for m, _ in named] == list(range(1, len(named) + 1)):
        return [FoundTopic(m[2], source) for m, source in named]
    for n, (title, *_) in enumerate(lines):
        out = []
        if TOPIC_LIKE.fullmatch(re.sub(r"^\d{1,2}\s*[.)\-]\s*|\s+(?:الرئيسية|الرئيسة)(?=\s*:?$)", "", _clean(title)).rstrip(" :")):
            for text, source, numbered in _unsigned(lines, n + 1, last=True):
                m = OUTCOME_LINE.fullmatch(text.strip())
                if not m and not numbered or MARKS.search(_digits(text)) or len(text) > 120 or re.search(r"[?؟]\s*$", text):
                    break
                out.append(FoundTopic(_clean(IN_WORDS.sub("", m["text"] if m else text)), source))
        if len(out) > 1:
            return out
    return []


def _hundred(found: list[FoundAssessment]) -> bool:
    weights = [a.weight for a in found]
    return len({a.name for a in found}) == len(found) > 1 and None not in weights and round(sum(weights), 6) == 100


def _inside_brackets(text: str, source: str) -> list[FoundAssessment]:
    """The activities that one line holds: "Course work: 60 (midterm 40, project 20)", when they add up to what stands before them."""
    if front := GRADED.match(text):  # "Grading: quizzes 20%, midterm 30% and final 50%."
        pieces = [SHARE_LINE.fullmatch(x) for x in re.split(r"\s*[,،;؛]\s*(?:and\s+)?|\s+and\s+", _clean(text[front.end() :]).translate(LATIN).rstrip("."))]
        found = [FoundAssessment(_clean(m["name"]), _plain(m["n"]), source) for m in pieces if m]
        return found if len(found) == len(pieces) and _hundred(found) else []
    whole = re.fullmatch(r"(.+?)\s*\(([^()]+)\)\s*\.?", _clean(text).translate(LATIN))
    outer = SHARE_LINE.fullmatch(whole[1]) if whole else None
    inner = [SHARE_LINE.fullmatch(x) for x in re.split(r"\s*[,،+;؛]\s*", whole[2])] if outer else []
    if len(inner) < 2 or not all(inner) or round(sum(float(m["n"]) for m in inner), 6) != float(outer["n"]):
        return []
    return [FoundAssessment(_clean(m["name"]), _plain(m["n"]), source) for m in inner]


def _listed_shares(lines: list[tuple[str, str]]) -> list[FoundAssessment]:
    """Lines one after another that give each activity its share: "Quizzes: 10%". They count only when they add up to a hundred."""
    run: list[FoundAssessment] = []
    for text, source in [*lines, ("", "")]:
        if text and (inner := _inside_brackets(text, source)):
            run += inner
            continue
        m = SHARE_LINE.fullmatch(re.sub(r"\s*(?:\.{3,}|_{3,}|…+)\s*", " : ", text.translate(LATIN))) if text else None
        if m and TOTAL_ROW.match(m["name"]):
            continue
        if m and not NAMED.match(text.translate(DIGITS)):
            run.append(FoundAssessment(_clean(m["name"]), _plain(m["n"]), source))
            continue
        if _hundred(run):
            return run
        run = []
    return []


def _listed_outcomes(lines: list[tuple[str, str, bool]], called: re.Pattern = OUTCOMES_TITLE) -> list[FoundClo]:
    """The lines under a title such as "Course Learning Outcomes", numbered or with points. A line with marks or a question is of a paper."""
    for n, (title, *_) in enumerate(lines):
        title = re.sub(r"[\u064b-\u0652]", "", _clean(title))
        if len(title) > 160 or not called.fullmatch(title) and not called.fullmatch(title.split(":")[0]):
            continue
        out, domain, before = [], "", True
        for text, source, numbered in _unsigned(lines, n + 1):
            if PLAN_TITLE.fullmatch(_clean(text)):
                break
            if title := _domain_of([text]) if len(text) < 60 and not numbered else "":
                domain = title
                continue
            m = OUTCOME_LINE.fullmatch(text.translate(LATIN).strip())
            if not m and not numbered:
                if not out and before and text != "|" and len(text) < 160:  # "By the end of the course the student will be able to:"
                    before = False
                    continue
                break
            said = _clean(m["text"] if m else text)
            if MARKS.search(_digits(text)) or text.rstrip().endswith(("?", "؟")):
                return []
            code = _code_of(m["code"] or m["letter"] or "", domain) if m else ""
            out.append(FoundClo(code, DOMAINS.get(code[:1], ""), said, "", source))
        if len(out) > 1:
            return out
    return []


def read_specification(path: Path, doc=None) -> Specification:
    """doc: the file, when it is already open."""
    path = Path(path)
    course: dict[str, Found] = {}
    clos: list[FoundClo] = []
    assessments: list[FoundAssessment] = []
    topics: list[FoundTopic] = []
    lines: list[tuple[str, str, bool]] = []
    wide: list[FoundAssessment] = []
    plan: list[FoundTopic] = []
    brief: list[tuple[str, str, str]] = []
    blocks: list[tuple] = []

    def keep(field: str, value: str, source: str) -> None:
        value = _clean(value).rstrip(".")
        if value and not UNFILLED.match(value):
            course.setdefault(field, Found(value, source))

    paragraphs = tables = 0
    doc = doc or _open(path)
    for kind, block in _blocks(doc.element.body):
        if kind == "p":
            paragraphs += 1
            text, place = SLASHED.sub(r"\1: ", _text(block)), _at(path, block, f"paragraph {paragraphs}")
            for label, value in _identity(text):
                keep(label, value, place)
            if text.strip():
                lines.append((text, place, _numbering(block, doc) is not None))
                blocks.append(("p", *lines[-1]))
                pieces = re.split(r"\s*[|•]\s*|\s{3,}|\t", text) if len(lines) <= 8 else [text]
                for piece in pieces:
                    if (m := BRIEF.match(piece)) and ":" in m[0]:
                        brief.append((m[1], piece[m.end() :], place))
                    elif len(pieces) > 1 and COURSE_CODE.search(text.translate(LATIN)) and (m := re.match(r"\s*(?:title|العنوان|الاسم)\s*:\s*(.+)", piece, re.IGNORECASE)):
                        brief.append(("course", m[1], place))
                    elif len(lines) <= 6 and len(piece) < 120 and (m := NAMES_IT.match(piece)) and NAME_AND_CODE.fullmatch(_clean(piece[m.end() :]).translate(LATIN)):
                        brief.append(("course", piece[m.end() :], place))
            continue
        above = _domain_of([lines[-1][0]]) if lines else ""  # Excel gives the first title of a table as a line of its own
        lines.append(("|", "", False))  # a table ends a list
        tables += 1
        source, rows = _at(path, block, f"table {tables}"), _rows(block)
        blocks.append(("t", rows, source, False))
        clos = clos or _clo_rows(rows, source) or above and _codes_and_texts(rows, source, above) or []
        assessments = assessments or _assessment_rows(rows, source)
        wide = wide or _assessment_rows(rows, source, wide=True) or _shares_in(rows, source)
        topics = topics or _topic_rows(rows, source)
        plan = plan or _topic_rows(rows, source, TOPIC_LIKE) or _plan_in(rows, source)
        for r, (row, after) in enumerate(zip(rows, rows[1:], strict=False), 1):  # "Name" says the course only right above its code
            if len(row) == len(after) == 2 and re.fullmatch(r"(?:الاسم|name|title|العنوان)\s*:?", _clean(row[0]), re.IGNORECASE) and re.fullmatch(r"الرمز(?:\s+والرقم)?\s*:?|code\s*:?", _clean(after[0]), re.IGNORECASE) and COURSE_CODE.fullmatch(_clean(after[1]).translate(LATIN)):
                brief.append(("course", row[1], _row(source, r)))
        for r, row in enumerate(rows, 1):
            if len(row) == 2 and (m := BRIEF.fullmatch(row[0])):
                brief.append((m[1], row[1], _row(source, r)))
            for name, value in zip(row, row[1:], strict=False):
                if re.fullmatch(r"\s*(?:code|الرمز|رمزه)\s*:?\s*", name, re.IGNORECASE) and re.search(r"\d{3}", value.translate(LATIN)):
                    brief.append(("code", value, _row(source, r)))
            for i, cell in enumerate(row):
                label = LABELS.get(cell.strip().rstrip(":").strip().lower())
                if label and i + 1 < len(row) and row[i + 1].strip().rstrip(":").strip().lower() not in LABELS:
                    keep(label, row[i + 1], _row(source, r))
                for name, value in _identity(cell):
                    keep(name, value, _row(source, r))
    for text, source, _ in lines[:4]:  # "CS 450: Computer Vision" at the top
        if len(text) < 80 and (top := NAME_AND_CODE.fullmatch(_clean(text).translate(LATIN))) and top["code2"] and not NOT_A_NAME.search(top["title2"]):
            brief.append(("course", text, source))
        elif (bare := CODE_THEN_NAME.fullmatch(_clean(text).translate(LATIN))) and not NOT_A_NAME.search(bare[2]):
            brief.append(("course", f"{bare[1]} - {bare[2]}", source))
    for label, value, source in brief:
        value = _clean(value).rstrip(".")
        if label.lower() in ("course", "المقرر") and (bare := CODE_THEN_NAME.fullmatch(value.translate(LATIN))) and not NOT_A_NAME.search(bare[2]):
            value = f"{bare[1]} - {bare[2]}"
        if both := NAME_AND_CODE.fullmatch(value.translate(LATIN)):
            keep("title", both["title"] or both["title2"], source)
            keep("code", both["code"] or both["code2"], source)
        elif COURSE_CODE.fullmatch(value.translate(LATIN)):
            keep("code", value, source)
        elif label.lower() in ("course", "subject", "المقرر") and len(value.split()) <= 8 and not CODE.fullmatch(value):
            keep("title", value, source)
    listed = [] if clos else _listed_outcomes(lines) or _listed_outcomes(lines, GOALS_TITLE)
    clos, assessments, topics = clos or listed, assessments or wide or _listed_shares([x[:2] for x in lines]), topics or plan or _listed_topics(lines)
    if not (clos and assessments and topics and {"title", "code"} <= course.keys()):
        from .shapes import fill  # it uses the patterns above

        named, more_clos, more_shares, more_topics = fill(blocks, course, clos, assessments, topics)
        course |= named
        clos, assessments, topics, listed = clos or more_clos, assessments or more_shares, topics or more_topics, listed or more_clos
    return Specification(course, clos, assessments, topics, bool(listed))


# --- Question papers


def key_words(text: str, letters: dict = DIGITS) -> list[str]:
    """The words that tell one assessment from another: "Midterm exam 2" gives midterm, 2."""
    text = re.sub(r"\bmid[\s\-]+term", "midterm", text.translate(letters).lower())
    words = [re.sub(r"^ال(?=\w{3})", "", w) for w in re.findall(r"[^\W\d_]+|\d+", text)]
    return [ROMAN.get(w, w) for w in words if w not in GENERIC]


def _same(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))


def _assessment_in(text: str, names: list[str], file_name: bool = False) -> str:
    words = key_words(text)
    hits = [n for n in names if (own := key_words(n)) and all(any(_same(o, w) for w in words) for o in own)]
    if not hits:  # "Final exam" for "Final Theory Exam": its first word and its numbers are enough when no other has them
        hits = [n for n in names if (own := key_words(n)) and (file_name or _is_title(text, n))
                and all(any(_same(o, w) for w in words) for o in [own[0], *(o for o in own if o.isdigit())])]  # fmt: skip
    return hits[0] if len(hits) == 1 else ""


def measured_by(methods: str, names: list[str]) -> set[str] | None:
    """The assessments that an outcome's "assessment methods" cell names. None when any part of it is unclear."""
    own = {n: key_words(n) for n in names}
    found: set[str] = set()
    for part in re.split(r"[\n,،;؛]", re.sub(r"\([^)]*\)", " ", methods)):  # brackets only explain
        words = [w for w in key_words(part) if w not in ("and", "or", "و")]
        named, last = set(), None
        for w in words:
            if not any(_same(w, o) for o in sum(own.values(), [])):
                return None
            if w.isdigit():  # "Assignment 1 & 2": each number belongs to the word before it
                numbered = {n for n, o in own.items() if last and _same(o[0], last) and w in o}
                if not numbered:
                    return None
                named |= numbered
                continue
            last = w
        for at, w in enumerate(words):
            followed = at + 1 < len(words) and words[at + 1].isdigit()
            if not w.isdigit() and not followed:
                named |= {n for n, o in own.items() if o and _same(o[0], w) and not (named & {n})}
        if words and not named or not words and part.strip():
            return None
        found |= named
    return found or None


def _digits(text: str) -> str:
    """The text with 0-9 for every numeral, and for marks written in words."""
    text = re.sub(r"(\d*)([¼½¾])", lambda m: f"{m[1] or 0}{HALVES[m[2]]}", text).translate(DIGITS)
    text = re.sub(r"(?<!\w)نصف درجة", "0.5 درجة", re.sub(r"(?<!\w)درجة ونصف", "1.5 درجة", text))
    text = re.sub(rf"(?<=[(\[])\s*درجة(?=\s+لكل\s+{_ANY})", "1 درجة", text)
    text = re.sub(rf"(لكل\s+{_ANY}\s*[:=]?\s*)درج(?:ة(?:\s+واحدة)?|(ت[اي]ن))(?!\w)", lambda m: f"{m[1]}{2 if m[2] else 1} درجة", text)
    text = re.sub(rf"(?<=[(\[])\s*درجت[اي]ن(?=\s+لكل\s+{_ANY})", "2 درجة", text)
    text = re.sub(r"(?<=[(\[])\s*(\d+)\s*M\s*(?=[)\]])", r"\1 marks", text)  # "(5M)", but "(5 m)" is a length
    text = re.sub(rf"[(\[]\s*(\d+(?:\.\d+)?)\s*[)\]]\s*(?={_UNIT})", r"\1 ", text)  # "(5) marks"
    text = NUMBER_WORDS.sub(lambda m: f"{_NAMED_NUMBERS[m[1].lower()] + (10 if m[2] else 0)} ", text)
    text = MARK_WORDS.sub(lambda m: f"{2 if m[1] else 1} درجة", text)
    return SAID_TWICE.sub(r"\1\2", SCORE_BOX.sub(r" (\1 marks)", text))


def _is_title(text: str, name: str) -> bool:
    """A line that says nothing but the assessment's name, whole or short, with or without its share: "Final exam (40%)"."""
    rest = re.sub(r"\d+(?:\.\d+)?\s*%", "", MARKS.sub("", _digits(text)))
    words = key_words(rest)
    return bool(name and words) and all(any(_same(w, o) for o in key_words(name)) for w in words)


ROMANS = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x")
NTH = ("اولا", "ثانيا", "ثالثا", "رابعا", "خامسا", "سادسا", "سابعا", "ثامنا")


def _label(match) -> tuple[str, int]:
    """Q1, Q1a or Q11 from a match of NAMED or PLAIN, and its number."""
    if match.re is BARE_START:
        word = (match["roman"] or match["word"] or match["nth"] or "").lower()
        number = (int(match["figure"] or match["closed"]) if not word else NTH.index(word) + 1 if match["nth"] else ORDER[_clean(word)] if match["word"] else ROMANS.index(word) + 1)
        return f"Q{number}", number
    if match.re in (CALLED, COUNTED):
        if match["ranked"]:
            return f"Q{int(match['ranked'])}", int(match["ranked"])
        if match["capital"]:
            return f"Q{ord(match['capital']) - 64}", ord(match["capital"]) - 64
        if match["roman"]:
            number = ROMANS.index(match["roman"].lower()) + 1
            return f"Q{number}", number
        number = int(match[2]) if match[2] else ORDER[_clean(match[4] or match["nth"]).lower()]
        return f"Q{number}{(match[3] or '').lower()}", number
    number = int(match[1]) if match[1] else ORDER[_clean(match[3]).lower()]
    part = (match[2] or "").lower() if match.re is NAMED else ""
    return f"Q{number}{part}", number


def _numbering(p, doc) -> str | None:
    """Which automatic list a paragraph belongs to, when it is a first-level numbered one."""
    props = _child(p, "pPr", "numPr")
    if props is not None:
        level, number = _child(props, "ilvl"), _child(props, "numId")
        if number is None or _value(number, "val") == "0" or (level is not None and _value(level, "val") != "0"):
            return None
        return "list " + _value(number, "val")
    style = _style(p, doc)
    return style if re.fullmatch(r"List Number", style) else None


def _style(p, doc) -> str:
    style = _child(p, "pPr", "pStyle")
    if style is None:
        return ""
    return next((s.name or "" for s in doc.styles if s.style_id == _value(style, "val")), "")


def _question(label: str, assessment: str, lines: list[str], source: str, known: list[str], unread: str,
              marks: str | None = None, codes: str = "", note: str = "", each: str | None = None, items: int = 0) -> Question:  # fmt: skip
    text = "\n".join(line.strip() for line in lines if line.strip())
    latin, notes = _digits(text), [note] if note else []
    if marks is not None:
        value = _amount(marks)
        notes += [] if value is not None else ["No marks found."]
    else:
        first_line, *others = latin.split("\n")
        others = [x for x in others if not TOTAL_ROW.match(x)]  # the total of the paper, not of this question
        every = [a or b for a, b in MARKS.findall("\n".join([first_line, *others]))]
        first = [a or b for a, b in MARKS.findall(first_line)]
        only = first if len(first) == 1 else every
        value = _plain(only[0]) if len(only) == 1 else None
        apiece = EACH.search(latin)
        if apiece and items:
            value = _plain(f"{items * float(apiece[1] or apiece[2]):g}")
            notes.append(f"Counted {items} parts of {apiece[1] or apiece[2]} marks each. Compare with the paper.")
        elif apiece:
            value = None
            notes.append("No marks found.")
        elif each and not every:
            value = _plain(each)
        elif value is None:
            notes.append(f"Several marks found: {', '.join(every)}." if every else "No marks found.")
        elif len(first) == 1 and len(every) > 1:
            notes.append(f"Several marks found: {', '.join(every)}.")
    named = list(dict.fromkeys(re.findall(r"\d+\.\d+", " ".join(MARKED_CLO.findall(latin)) + " " + codes.translate(DIGITS))))
    strange = [c for c in named if c not in known]
    if strange:
        notes.append(f"The paper names outcome {', '.join(strange)}, which is not in the specification.")
    if len(named) > 1:
        notes.append(f"The paper names more than one outcome: {', '.join(named)}. Split the question into parts, each with its marks.")
    if unread:
        notes.append(f"Has {unread}. Mateen reads text only: compare it with the paper.")
    outcome = named[0] if len(named) == 1 and not strange else ""
    return Question(label, assessment, value, text, source, tuple(named), outcome, " ".join(notes))


def _marks(lines: list[str], bare: bool) -> list[str]:
    text = _digits("\n".join(lines))
    return [a or b for a, b in MARKS.findall(text)] or (BARE.findall(text) if bare else [])


def _parts(q: dict, bare: bool) -> list[dict]:
    """A question whose parts (a), (b) each have marks becomes one question for each part, with the shared text before it."""
    lines = q["lines"]
    starts = [n for n, line in enumerate(lines) if n and PART.match(line)]
    shared = lines[: starts[0]] if starts else lines
    parts = [lines[a:b] for a, b in zip(starts, [*starts[1:], len(lines)])]
    marks = [_marks([x for x in part if not TOTAL_ROW.match(x)], bare) for part in parts]
    whole = _marks(shared, bare)
    if not 2 <= len(parts) <= 26 or any(len(m) != 1 for m in marks) or (whole and [_plain(x) for x in whole] != [sum(_plain(m[0]) for m in marks)]):
        only = _marks(lines[:1], True) or _marks(lines, True)
        return [{**q, "marks": only[0]} if bare and not _marks(lines, False) and len(only) == 1 else q]
    return [{**q, "label": f"{q['label']}{ascii_lowercase[n]}", "lines": [*shared, *part], "marks": m[0], "note": q["note"] if not n else "", "each": None}
            for n, (part, m) in enumerate(zip(parts, marks, strict=True))]  # fmt: skip


def _shown_text(run) -> bool:
    return any(_name(c) == "t" and (c.text or "").strip() for c in run)


def _unread(block) -> str:
    names = {_name(e) for e in block.iter()}
    kinds = [w for w, tags in (("an equation", {"oMath"}), ("a picture", {"drawing", "pict", "object"})) if names & tags]
    if any(_hidden(e) and _shown_text(e) for e in block.iter()):
        kinds.append("hidden text")
    return " and ".join(kinds)


def _total(text: str) -> int | float | None:
    """The marks in a line such as "Total: 30 marks"."""
    text = _digits(text)
    if re.match(r"total\s*[-+*/]?=|\w+\s*[-+*/]?=\s*[^\W\d]", text.strip()):  # a line of code: total = total / 2
        return None
    return _amount(text) if TOTAL_ROW.match(text.strip()) and len(text) < 60 else None


def repeated(questions: list[Question]) -> list[Question]:
    """The same words asked twice, as in two versions of one exam, would count twice."""
    seen: dict[str, str] = {}
    out = []
    for q in questions:
        words = " ".join(key_words(MARKS.sub("", _digits(re.sub(NAMED, "", _digits(q.text), count=1)))))
        if len(words.split()) >= 4 and words in seen:
            q = replace(q, note=f"The same text is in {seen[words]}. {q.note}".strip())
        seen.setdefault(words, q.source)
        out.append(q)
    return out


def _cover(rows: list[list[str]]) -> dict[str, int | float]:
    """The marks of each question from the table on the cover, which names the questions but does not ask them."""

    def label(cell: str) -> str:
        cell = cell.translate(DIGITS).strip().rstrip(".):")
        number = NAMED.fullmatch(cell) or PLAIN.fullmatch(cell) or re.fullmatch(r"(\d{1,2})", cell)
        return _label(number)[0] if number and number.re is NAMED else f"Q{number[1]}" if number else ""

    for table in (rows, [list(r) for r in zip(*rows, strict=False)]):  # the questions stand in a column or in a row
        if not table or not QUESTION_HEAD.search(table[0][0]) and not NAMED.match(table[0][0]):
            continue
        body = [r for r in table[1:] if r[0].strip() and not TOTAL_ROW.match(r[0].strip())]
        if any(i and (QUESTION_HEAD.search(h) or TEXT_HEAD.fullmatch(_clean(h))) and any(i < len(r) and re.search(r"[^\W\d_]{2}", r[i]) and not label(r[i]) for r in body) for i, h in enumerate(table[0])):
            continue  # "Question No. | Question | Marks" asks them
        if not body or not all(label(r[0]) for r in body):
            continue
        for i, head in enumerate(table[0]):
            if i and MARK_HEAD.search(head) and all(i < len(r) and _amount(r[i]) is not None for r in body):
                return {label(r[0]): _amount(r[i]) for r in body}
    return {}


def _asked_in(row: list[str]):
    """The number of a question that has a table row, or a whole table, of its own."""
    number = NAMED.match(row[0].translate(DIGITS)) if row else None
    rest = " ".join(c for i, c in enumerate(row) if i == 0 or c != row[i - 1])[number.end() :] if number else ""
    return number if len(re.findall(r"[^\W\d_]{2,}", MARKS.sub("", _digits(rest)))) > 2 else None


def _titled(rows: list[list[str]]):
    """The number of a question whose table begins with a row of its number and marks, and says it below."""
    head = [c for i, c in enumerate(rows[0]) if c.strip() and (not i or c != rows[0][i - 1])] if len(rows) > 1 else []
    if len(head) != 2 or not MARKS.search(_digits(head[1])) or len(re.findall(r"[^\W\d_][^\W\d_\s]*", re.sub(r"[\u064b-\u0652]", "", " ".join(rows[1])))) < 2 or NAMED.match(rows[1][0].translate(DIGITS)):
        return None
    return NAMED.fullmatch(head[0].translate(DIGITS).strip().rstrip(".:"))


def _question_table(rows: list[list[str]], form: bool) -> tuple[int, int, int | None, int | None] | None:
    """Columns of question, marks, label and outcome when the table is a list of questions, or a marking form."""
    head = rows[0] if rows else []
    marks = [i for i, h in enumerate(head) if MARK_HEAD.search(h)]
    clos = [i for i, h in enumerate(head) if re.search(r"\bCLOs?\b", h, re.IGNORECASE) or OUTCOME_HEAD.search(h)]
    texts = [i for i, h in enumerate(head) if QUESTION_HEAD.search(h) and i not in marks and i not in clos]
    if form and not texts:
        texts = [i for i, h in enumerate(head) if FORM_HEAD.search(h) and i not in marks and i not in clos]
    if not marks or not texts:
        return None
    # "Question No. | Question | Marks": the last heading that says question holds the text
    at = texts[-1]
    if all(re.fullmatch(r"\d*", r[at].translate(DIGITS).strip()) for r in rows[1:] if len(r) > at):  # "Question | Part | Text | Marks"
        at = next((i for i, h in enumerate(head) if i > at and TEXT_HEAD.fullmatch(_clean(h))), at)
    return at, marks[0], 0 if at > 0 else None, clos[0] if clos else None


def _called(texts: list[str]) -> list:
    """Where the questions start, in a paper that calls them problems, exercises or tasks, one after another from the first."""
    starts = [CALLED.match(t) for t in texts]
    if not any(starts):  # any other word that counts, when each of its lines has marks: "النشاط الأول: 5 درجات"
        starts = [m if (m := COUNTED.match(t)) and MARKS.search(t) and not SECTION.match(t) else None for t in texts]
    found = [m for m in starts if m]
    if len(found) < 2 or len({(m["what"] or m["asked"] or "question").lower() for m in found}) > 1 or [_label(m)[1] for m in found] != list(range(1, len(found) + 1)):
        return []
    if any(PLAIN.match(t) and MARKS.search(t) for t in texts):  # these are titles over the numbered questions
        return []
    return starts


def read_questions(path: Path, assessments: list[str], codes: list[str], doc=None) -> list[Question]:
    """Every question of a paper in order. Text after a question's first line belongs to it until the next one."""
    path = Path(path)
    doc = doc or _open(path)
    blocks = list(_blocks(doc.element.body))
    texts = [LEAD.sub("", _digits(_text(b)), count=1) if kind == "p" else "" for kind, b in blocks]
    # One way of numbering per file, the clearest that it uses, so that steps and choices are not questions.
    lists = [_numbering(b, doc) if kind == "p" else None for kind, b in blocks]
    main_list = next((x for x in lists if x), None)
    if any(NAMED.match(t) for t in texts):
        starts = [NAMED.match(t) for t in texts]
    elif called := _called(texts):
        starts = called
    elif any(PLAIN.match(t) for t in texts):
        starts = [PLAIN.match(t) for t in texts]
    elif main_list:
        starts = [x == main_list for x in lists]
    else:
        starts = [m if (m := BARE_START.match(t)) and MARKS.search(t) else None for t in texts]
        found = [_label(m)[1] for m in starts if m]
        if len(found) < 2 or found != list(range(1, len(found) + 1)):
            starts = [False] * len(texts)

    out: list[Question | dict] = []
    current: dict | None = None
    from_name = section = _assessment_in(path.stem, assessments, file_name=True)
    paragraphs = tables = automatic = last = 0
    covers: dict[tuple[str, str], int | float] = {}
    each: str | None = None  # "(2 marks each)" above a group of questions
    totals: list[tuple[int, int | float]] = []  # the paper says so after this many questions
    first, asked_for = next((n for n, s in enumerate(starts) if s), len(texts)), sum(map(bool, starts))
    said = [t if kind == "p" else " ".join(c for row in _rows(b) for c in row) if n < first < len(texts) else "" for n, ((kind, b), t) in enumerate(zip(blocks, texts, strict=True))]
    choice = any(_lets_choose(t, asked_for, inside=n >= first) for n, t in enumerate(said) if not (n >= first and starts[n]))

    def close() -> None:
        nonlocal current
        if current:
            current["unread"] = " and ".join(sorted(current["unread"]))
            out.append(current)
        current = None

    for at, ((kind, block), start) in enumerate(zip(blocks, starts, strict=True)):
        if kind == "p":
            paragraphs += 1
            text = _text(block)
            if not start:
                apiece = EACH.search(_digits(text))
                following = next((n for n in range(at + 1, len(blocks)) if blocks[n][0] == "tbl" or texts[n].strip()), None)
                if len(text) < 150 and following is not None and starts[following] and (apiece or SECTION.match(text) or SECTION.match(texts[at])):
                    close()  # a title above a group of questions
                    each, automatic, last = (apiece[1] or apiece[2]) if apiece else None, 0, 0
                    continue
                heading = _style(block, doc).lower().startswith(("heading", "title"))
                title = _assessment_in(text, assessments) if heading or (not out and not current and not from_name) else ""
                if not title and not from_name and len(text) < 80:
                    named = _assessment_in(text, assessments)
                    title = named if _is_title(text, named) else ""
                if not title and not from_name and len(text) < 150 and following is not None:  # "Midterm exam: 25%, 50 marks, week 7"
                    below, body = blocks[following]
                    if starts[following] or below == "tbl" and _question_table(_rows(body), form=False):
                        lead = re.split(r"\s*(?:[:(،,|]|\s[-–—]\s)", text, maxsplit=1)[0]
                        named = _assessment_in(lead, assessments) if lead != text else ""
                        title = named if _is_title(lead, named) else ""
                        heading = heading or bool(title)
                if title and (heading or len(text) < 80):
                    close()
                    section, automatic, last = title, 0, 0
                    continue
            else:
                close()
                automatic += 1
                label, number = (f"Q{automatic}", automatic) if start is True else _label(start)
                missed = f"Question {last + 1} was not found before this one. Compare with the paper." if number > last + 1 else ""
                last = number
                current = {"label": label, "assessment": section, "lines": [], "unread": set(),
                           "source": _at(path, block, f"paragraph {paragraphs}"), "note": missed, "each": each, "items": 0}  # fmt: skip
            if (total := _total(text)) is not None:
                totals.append((len(out) + bool(current), total))
            if current:
                current["lines"].append(text)
                current["items"] += bool(not start and (PLAIN.match(texts[at]) or lists[at]))
                current["unread"] |= {_unread(block)} - {""}
            continue
        tables += 1
        rows = _rows(block)
        if on_cover := _cover(rows):
            covers |= {(section, label): marks for label, marks in on_cover.items()}
            continue
        columns = _question_table(rows, form=current is None)
        if columns is None:
            titled = _titled(rows) if rows else None
            if rows and (titled or _asked_in(rows[0])):
                for r, row in enumerate(rows, 1):
                    if number := titled if titled and r == 1 else _asked_in(row):
                        close()
                        label, last = _label(number)
                        current = {"label": label, "assessment": section, "lines": [], "unread": set(),
                                   "source": _at(path, block, f"table {tables}, row {r}"), "note": "", "each": each, "items": 0}  # fmt: skip
                    current["lines"].append(" ".join(c for i, c in enumerate(row) if i == 0 or c != row[i - 1]))
                current["unread"] |= {_unread(block)} - {""}
                continue
            if current:
                current["lines"] += [" | ".join(row) for row in rows]
                current["items"] += sum(any(len(c.split()) > 2 for c in row) for row in rows)
                current["unread"] |= {_unread(block)} - {""}
            continue
        at, marks, label, clo = columns
        exam = next((i for i, h in enumerate(rows[0]) if EXAM_HEAD.fullmatch(h.strip()) and i not in (at, marks, clo)), None)
        if exam is not None and label == exam:  # the first column names the exam, and the next one may hold the number
            label = exam + 1 if exam + 1 < at and exam + 1 not in (marks, clo) else None
        part = next((i for i, h in enumerate(rows[0]) if PART_HEAD.fullmatch(_clean(h)) and i not in (at, marks, label)), None)
        asked = [row[at].translate(DIGITS).strip().rstrip(".):") for row in rows[1:] if at < len(row)]
        if all(not x or x.isdigit() or NAMED.fullmatch(x) or TOTAL_ROW.match(x) for x in asked):
            continue  # the cover's table of marks: it names the questions but does not ask them
        close()
        for r, (row, tr) in enumerate(zip(rows[1:], list(_inside(block, "tr"))[1:], strict=True), 2):
            if any(TOTAL_ROW.match(c.strip()) for c in row) and len(row) > marks and _amount(row[marks]) is not None:
                totals.append((len(out), _amount(row[marks])))
            if len(row) < len(rows[0]) or not row[at].strip() or any(TOTAL_ROW.match(c.strip()) for c in row):
                continue
            name = _clean(row[label]).translate(LATIN) if label is not None else str(r - 1)
            number = NAMED.fullmatch(name.translate(DIGITS).rstrip(".):")) or re.fullmatch(r"(\d+)", name.rstrip(".):"))
            if number:
                name = _label(number)[0]
            if part is not None and re.fullmatch(r"[a-hأ-ي]", letter := row[part].strip().strip("().").lower()):
                name += {"أ": "a", "ب": "b", "ج": "c", "د": "d", "هـ": "e", "و": "f"}.get(letter, letter)
            of = section if exam is None else _assessment_in(row[exam], assessments)
            out.append(_question(name, of, [row[at]], _at(path, tr, f"table {tables}, row {r}"), codes, _unread(tr),
                                 row[marks], row[clo] if clo is not None else ""))  # fmt: skip
    close()
    if not out:
        raise InputError([f"{path.name}: no questions were found. Start each one with a number, such as Q1 or السؤال الأول."])
    unmarked = [q["lines"] for q in out if isinstance(q, dict) and not _marks(q["lines"], False)]
    bare = all(_marks(lines, True) for lines in unmarked)  # one without a number, and "(2)" may be an equation
    found = [x for q in out for x in ([_question(known=codes, **p) for p in _parts(q, bare)] if isinstance(q, dict) else [q])]
    if not choice:
        sizes = [len(_parts(q, bare)) if isinstance(q, dict) else 1 for q in out]
        for asked, total in totals:
            end = sum(sizes[:asked])
            own = [q.marks for q in found[:end]]
            same = [q.marks for q in found[:end] if q.assessment == found[end - 1].assessment] if end else []
            sums = {round(sum(x), 6) for x in (own, same, own[end - sizes[asked - 1] :]) if x and None not in x} if end else set()
            if sums and total not in sums and None not in own:
                note = f"The paper's total is {total} marks, but its questions add up to {_plain(f'{sum(same):g}')}."
                found[end - 1] = replace(found[end - 1], note=f"{note} {found[end - 1].note}".strip())
    for (paper, label), marks in covers.items():
        own = [n for n, q in enumerate(found) if q.assessment == paper and re.fullmatch(rf"{label}[a-z]?", q.label)]
        if len(own) == 1 and found[own[0]].marks is None and "No marks found." in found[own[0]].note:
            found[own[0]] = replace(found[own[0]], marks=marks, note=found[own[0]].note.replace("No marks found.", "").strip())
        elif own and all(found[n].marks is not None for n in own) and round(sum(found[n].marks for n in own), 6) != marks:
            found[own[0]] = replace(found[own[0]], note=f"The cover gives this question {marks} marks. {found[own[0]].note}".strip())
    if choice:
        known = {total for _, total in totals}
        note = f"{CHOICE} The paper's total is {known.pop()} marks." if len(known) == 1 else CHOICE
        found = [replace(q, note=f"{note} {q.note}".strip()) for q in found]
    return found
