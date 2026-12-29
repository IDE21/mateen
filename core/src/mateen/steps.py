"""Teaching steps for the suggestions. Mateen picks one that suits the outcome; the model only names things of that outcome to use it with.

Left to itself the model proposed "real-world case studies" for every outcome of every course, and when it wrote
a given step in its own words it bent it.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    what: str
    act: str  # what the instructor prepares, when it is used, and how to see that it helped. {} is an assessment of the outcome
    support: str  # what it needs from the department
    find: str  # what the model names for it: a key of FIND, or empty when the step says all


FIND = {
    "ideas": "six different terms, rules or parts of the subject that this outcome covers, each by its own name, 1 to 5 words",
    "pair": "two terms or methods of the same sort within this outcome that beginners mix up, each by its own name, 1 to 5 words",
    "tasks": "six small, definite and different tasks for this outcome with the thing to work on, as in an exam, 6 to 16 words",
    "cases": "six definite and different situations that still need a judgement for this outcome: who, and what happened, 8 to 18 words, without saying what is right",
}
SHOWN = {  # examples from subjects that are unlikely to be the course: the model copies their form
    "ideas": ("Explain the parts of a sailing ship", ["mainsail", "keel", "rudder"], "يصف أجزاء السفينة الشراعية", ["الشراع الرئيس", "العارضة السفلية", "الدفة"]),
    "pair": ("Describe the instruments of an orchestra", ["viola", "violin"], "يصف آلات الفرقة الموسيقية", ["العود", "القانون"]),
    "tasks": (
        "Plan a sea voyage", ["Set a course between two ports that avoids one marked reef", "Find the arrival time for 90 miles at 12 knots"],
        "يخطط رحلة بحرية", ["حدد مسارًا بين ميناءين يتجنب شعابًا مرجانية معلّمة", "أوجد وقت الوصول لمسافة تسعين ميلًا بسرعة ثابتة"],
    ),
    "cases": (
        "Judge the safety of a voyage", ["A captain leaves port with a storm warning because the cargo is late", "A small boat carries ten people and has six life jackets"],
        "يحكم على سلامة الرحلة البحرية", ["قبطان يغادر الميناء رغم تحذير من عاصفة لأن الشحنة متأخرة", "قارب صغير يحمل عشرة أشخاص وفيه ست سترات نجاة"],
    ),
}  # fmt: skip

KINDS = (  # by the verb of an outcome of skills, the first that fits
    ("talk", r"communicat|present|advis|explain|report|counsel|persuad|يتواصل|يعرض|يقدم|يشرح|يقنع|ينصح|يحاور"),
    ("count", r"calculat|comput|solv|estimat|measur|determin|deriv|prove|يحسب|يحل |يقدر|يقيس|يوجد|يستنتج|يبرهن|يشتق"),
    ("judge", r"analy|evaluat|assess|judg|detect|diagnos|interpret|compar|critici|identif|review|select|choos|test|troubleshoot|respond"
              r"|يحلل|يقيم|يحكم|يشخص|يفسر|يقارن|ينقد|يكتشف|يراجع|يختار|يميز|يختبر|يلاحظ|يناقش"),
    ("make", r"writ|draw|design|build|creat|develop|plan|implement|configur|program|produc|prepar|model|translat|appl|conduct|use"
             r"|يكتب|يرسم|يصمم|يبني|ينشئ|يطور|يخطط|ينفذ|يعد|يبرمج|ينتج|يصوغ|يضع|يترجم|يطبق|يستخدم|يهيئ|يقسم|يوظف"),
)  # fmt: skip

EN = {
    "know": (
        Step(
            "Open a lecture with three recall questions without marks, answered from memory before the notes are opened.",
            "Prepare the questions with their answers, and use them at the start of a lecture two weeks before {}. Repeat the ones that few could answer a week later.",
            "No extra resources: ten minutes of a lecture.",
            "ideas",
        ),
        Step(
            "Let students fill a table that sets two ideas which are easily confused side by side, and write how to tell them apart.",
            "Prepare the empty table and a filled one for yourself. Use it in the lecture after both ideas were taught, and put one question about the difference in {}.",
            "No extra resources: one printed page for each student.",
            "pair",
        ),
        Step(
            "Give students a short text with mistakes in it, to find and correct in pairs.",
            "Write half a page with three planted mistakes. Use it in class before {}, and discuss each correction with everyone.",
            "Another instructor of the course to review the text once.",
            "ideas",
        ),
        Step(
            "Let each student explain one idea to a neighbour in two minutes, while the neighbour writes what was missing.",
            "Give each pair two ideas and a small card for the notes. Use it at the end of the unit, collect the cards, and explain again what was missing in many of them before {}.",
            "No extra resources: a room where pairs can talk.",
            "ideas",
        ),
    ),
    "count": (
        Step(
            "Show one problem solved in full, then a similar one with the last steps left to the students, then one without help.",
            "Prepare the three problems on one sheet. Use it in the lecture where the method is taught, and give a similar problem without marks a week before {}.",
            "A teaching assistant for one tutorial hour.",
            "tasks",
        ),
        Step(
            "Give students a solution with one wrong step, to find it, correct it and say what it changes in the result.",
            "Take the mistake that you corrected most often. Use the solution in class before {}, and let students write the check that would have caught it.",
            "A shared bank of solved problems for the course.",
            "tasks",
        ),
        Step(
            "Mix problems that need different methods in one sheet, and ask for the method and the reason before any calculation.",
            "Prepare six short problems in mixed order. Use them after the last method was taught and before {}, and mark only the choice of the method.",
            "A shared bank of solved problems for the course.",
            "tasks",
        ),
    ),
    "judge": (
        Step(
            "Give two groups the same case, let each write its judgement and its evidence, then compare the two in class.",
            "Prepare the case on one page and the points that a good judgement mentions. Use it at least two weeks before {}, and keep the best answer as a model.",
            "Two or three cases approved by the instructors of the course.",
            "cases",
        ),
        Step(
            "Show a good and a weak answer to the same task, and let students mark both with the marking guide before they write their own.",
            "Write the two answers, or use former ones without names. Use them when the task is given out, before {}, and let students write one rule that they learned.",
            "Consent to use former answers without names.",
            "cases",
        ),
        Step(
            "Ask for the judgement in three lines: what was seen, what it means, and what else could explain it.",
            "Prepare a form with the three lines. Use it for one short case in each unit, and ask for the same three lines in {}.",
            "No extra resources: one form for the answers.",
            "cases",
        ),
    ),
    "make": (
        Step(
            "Divide the task into a first version without marks, comments on it, and a final version.",
            "Set the date of the first version two weeks before {}. Write at most three comments on each, and ask students to say in one line what they changed.",
            "Time in the course plan between the two versions.",
            "tasks",
        ),
        Step(
            "Give students the marking guide with the task, and let them check their own work against it before they hand it in.",
            "Turn the marking guide into a list of at most eight checks. Hand it out with the task, and collect the filled list with the work in {}.",
            "A marking guide agreed on by all sections.",
            "tasks",
        ),
        Step(
            "Work through one small example in front of the class, saying the reason for each choice aloud, before students start their own.",
            "Choose an example that takes fifteen minutes. Use it in the lecture before the task is given out, let students repeat it with one change, and look at that change before {}.",
            "A room or laboratory with a screen that all can see.",
            "tasks",
        ),
    ),
    "talk": (
        Step(
            "Let students practise in threes: one speaks, one listens, one fills a short observation form, and then they change places.",
            "Prepare the form with five points and one situation for each round. Use one lecture hour for three rounds before {}, and collect the forms.",
            "A room where small groups can talk.",
            "cases",
        ),
        Step(
            "Let each student record a two-minute attempt, judge it with the marking guide, and repeat it once.",
            "Give the marking guide first. Ask for the recording and the student's own judgement two weeks before {}, and comment on the judgement, not only on the attempt.",
            "A quiet place, and permission to record for teaching only.",
            "cases",
        ),
    ),
    "value": (
        Step(
            "Discuss one situation with no easy answer: each student writes a decision and a reason before the discussion, and may change it after.",
            "Prepare the situation in five lines. Use it before {}, keep both answers of each student, and look at the reasons, not at the decision.",
            "Situations reviewed by an experienced practitioner.",
            "",
        ),
        Step(
            "Let students keep a short log of what each one did and decided, and discuss it with them once before the end.",
            "Prepare a form with a date, the work done and the decision taken. Start it with the first task, look at it halfway, and hand it in with {}.",
            "One form for the log in all sections.",
            "",
        ),
        Step(
            "Give students a short list of behaviours that can be seen, to judge themselves and one colleague by it halfway through the task.",
            "Write at most six behaviours. Explain them with the first task, use the list halfway, and use the same list for the mark in {}.",
            "A list of behaviours agreed on by all sections.",
            "",
        ),
    ),
}
AR = {
    "know": (
        Step(
            "تُفتتح محاضرة بثلاثة أسئلة استرجاع بلا درجات، يجيب عنها الطلاب من الذاكرة قبل فتح المذكرات.",
            "تُعدّ الأسئلة وإجاباتها، وتُستخدم في بداية محاضرة قبل «{}» بأسبوعين، ثم تُعاد بعد أسبوع الأسئلة التي كثر الخطأ فيها.",
            "لا يلزم مورد إضافي سوى عشر دقائق من المحاضرة.",
            "ideas",
        ),
        Step(
            "يملأ الطلاب جدولًا يضع فكرتين يسهل الخلط بينهما جنبًا إلى جنب، ويكتبون كيف يُفرَّق بينهما.",
            "يُعدّ الجدول فارغًا ونسخة مملوءة للمدرس، ويُستخدم في المحاضرة التي تلي شرح الفكرتين، ويوضع سؤال واحد عن الفرق في «{}».",
            "لا يلزم مورد إضافي سوى ورقة مطبوعة لكل طالب.",
            "pair",
        ),
        Step(
            "يُعطى الطلاب نصًا قصيرًا فيه أخطاء ليكتشفوها ويصححوها في أزواج.",
            "يُكتب نصف صفحة فيه ثلاثة أخطاء مقصودة، ويُستخدم في القاعة قبل «{}»، ثم يُناقش كل تصحيح مع الجميع.",
            "مراجعة النص مرة واحدة من أستاذ آخر يدرّس المقرر.",
            "ideas",
        ),
        Step(
            "يشرح كل طالب فكرة واحدة لزميله في دقيقتين، ويكتب الزميل ما غاب عن الشرح.",
            "يُعطى كل زوج فكرتين وبطاقة صغيرة للملاحظات في نهاية الوحدة، ثم تُجمع البطاقات ويُعاد شرح ما تكرر غيابه قبل «{}».",
            "لا يلزم مورد إضافي سوى قاعة تسمح بالعمل في أزواج.",
            "ideas",
        ),
    ),
    "count": (
        Step(
            "تُعرض مسألة محلولة كاملة، ثم مسألة مثلها يُترك آخر خطواتها للطلاب، ثم مسألة بلا مساعدة.",
            "تُعدّ المسائل الثلاث في ورقة واحدة، وتُستخدم في محاضرة شرح الطريقة، ثم تُعطى مسألة مشابهة بلا درجات قبل «{}» بأسبوع.",
            "معيد لساعة تمارين واحدة.",
            "tasks",
        ),
        Step(
            "يُعطى الطلاب حلًا فيه خطوة خاطئة ليجدوها ويصححوها ويبيّنوا أثرها في الناتج.",
            "يُختار الخطأ الأكثر تكرارًا في التصحيح، ويُستخدم الحل في القاعة قبل «{}»، ثم يكتب الطلاب المراجعة التي كانت ستكشفه.",
            "بنك مشترك للمسائل المحلولة في المقرر.",
            "tasks",
        ),
        Step(
            "تُجمع في ورقة واحدة مسائل تحتاج إلى طرق مختلفة، ويُطلب اسم الطريقة وسبب اختيارها قبل أي حساب.",
            "تُعدّ ست مسائل قصيرة بترتيب مختلط، وتُستخدم بعد شرح آخر طريقة وقبل «{}»، ويُصحح فيها اختيار الطريقة فقط.",
            "بنك مشترك للمسائل المحلولة في المقرر.",
            "tasks",
        ),
    ),
    "judge": (
        Step(
            "تُعطى مجموعتان الحالة نفسها، وتكتب كل مجموعة حكمها ودليلها، ثم يُقارن الحكمان في القاعة.",
            "تُعدّ الحالة في صفحة واحدة مع النقاط التي يذكرها الحكم الجيد، وتُستخدم قبل «{}» بأسبوعين على الأقل، وتُحفظ أفضل إجابة نموذجًا.",
            "حالتان أو ثلاث يعتمدها مدرسو المقرر.",
            "cases",
        ),
        Step(
            "تُعرض إجابة جيدة وأخرى متواضعة للمهمة نفسها، ويقيّمهما الطلاب بدليل التصحيح قبل كتابة إجاباتهم.",
            "تُكتب الإجابتان أو تُؤخذان من أعمال سابقة بلا أسماء، وتُستخدمان عند توزيع المهمة قبل «{}»، ثم يكتب كل طالب قاعدة واحدة تعلمها.",
            "الإذن باستخدام إجابات سابقة بلا أسماء.",
            "cases",
        ),
        Step(
            "يُكتب الحكم في ثلاثة أسطر: ما لوحظ، وما معناه، وما التفسير الآخر الممكن.",
            "يُعدّ نموذج بالأسطر الثلاثة، ويُستخدم مع حالة قصيرة في كل وحدة، وتُطلب الأسطر نفسها في «{}».",
            "لا يلزم مورد إضافي سوى نموذج واحد للإجابة.",
            "cases",
        ),
    ),
    "make": (
        Step(
            "تُقسم المهمة إلى نسخة أولى بلا درجة، ثم ملاحظات عليها، ثم نسخة نهائية.",
            "يُحدد موعد النسخة الأولى قبل «{}» بأسبوعين، وتُكتب على كل نسخة ثلاث ملاحظات على الأكثر، ويذكر الطالب في سطر واحد ما غيّره.",
            "وقت في خطة المقرر بين النسختين.",
            "tasks",
        ),
        Step(
            "يُعطى الطلاب دليل التصحيح مع المهمة، ويراجعون به عملهم قبل تسليمه.",
            "يُحوَّل دليل التصحيح إلى قائمة من ثمانية بنود على الأكثر، وتُوزع مع المهمة، وتُسلَّم القائمة مملوءة مع العمل في «{}».",
            "دليل تصحيح متفق عليه بين الشعب.",
            "tasks",
        ),
        Step(
            "يُنجز المدرس مثالًا صغيرًا أمام الطلاب ويذكر سبب كل اختيار بصوت مسموع قبل أن يبدؤوا عملهم.",
            "يُختار مثال يكفيه ربع ساعة، ويُستخدم في المحاضرة التي تسبق توزيع المهمة، ثم يعيده الطلاب مع تغيير واحد ويُراجع هذا التغيير قبل «{}».",
            "قاعة أو معمل بشاشة يراها الجميع.",
            "tasks",
        ),
    ),
    "talk": (
        Step(
            "يتدرب الطلاب في ثلاثيات: متحدث، ومستمع، وملاحظ يملأ نموذجًا قصيرًا، ثم يتبادلون الأدوار.",
            "يُعدّ النموذج بخمس نقاط وموقف لكل جولة، وتُخصص ساعة محاضرة لثلاث جولات قبل «{}»، ثم تُجمع النماذج.",
            "قاعة تسمح بعمل المجموعات الصغيرة.",
            "cases",
        ),
        Step(
            "يسجل كل طالب محاولة من دقيقتين، ويقيّمها بنفسه بدليل التصحيح، ثم يعيدها مرة واحدة.",
            "يُعطى دليل التصحيح أولًا، ويُطلب التسجيل وتقييم الطالب لنفسه قبل «{}» بأسبوعين، ويُعلَّق على التقييم لا على المحاولة وحدها.",
            "مكان هادئ وإذن بالتسجيل لغرض التعليم فقط.",
            "cases",
        ),
    ),
    "value": (
        Step(
            "يُناقش موقف ليس له جواب سهل: يكتب كل طالب قراره وسببه قبل النقاش، وله أن يغيّره بعده.",
            "يُكتب الموقف في خمسة أسطر، ويُستخدم قبل «{}»، وتُحفظ إجابتا كل طالب، ويُنظر إلى الأسباب لا إلى القرار.",
            "مواقف يراجعها ممارس ذو خبرة.",
            "",
        ),
        Step(
            "يحتفظ الطلاب بسجل قصير لما فعله كل منهم وما قرره، ويناقشونه مع المدرس مرة قبل النهاية.",
            "يُعدّ نموذج فيه التاريخ والعمل المنجز والقرار، ويبدأ مع أول مهمة، ويُراجع في منتصفها، ويُسلَّم مع «{}».",
            "نموذج موحد للسجل في كل الشعب.",
            "",
        ),
        Step(
            "يُعطى الطلاب قائمة قصيرة بسلوكيات يمكن ملاحظتها، ويقيّم بها كل طالب نفسه وزميلًا له في منتصف المهمة.",
            "تُكتب ستة سلوكيات على الأكثر، وتُشرح مع أول مهمة، وتُستخدم في منتصفها، ثم تُعتمد القائمة نفسها للدرجة في «{}».",
            "قائمة سلوكيات متفق عليها بين الشعب.",
            "",
        ),
    ),
}
# Words that name nothing by themselves
EMPTY = (
    "the and for with that this from هذا هذه التي الذي على إلى"
    " concept concepts basics basic definition definitions term terms theory theories principle principles introduction part parts component components"
    " stage phase step first second third example importance type types"
    " مفهوم مفاهيم أساس أسس الأساسيات تعريف تعريفات مصطلح مصطلحات نظرية نظريات مبدأ مبادئ مقدمة جزء أجزاء مكون مكونات"
    " مرحلة خطوة الأول الأولى الثاني الثانية الثالث الثالثة مثال أهمية نوع أنواع"
)
MARKS = re.compile("[\u064b-\u0652\u0640]")


def kind(code: str, text: str) -> str:
    """Knowledge, skills or values by the code of the framework; a skill further by its first verb."""
    if code.startswith("1"):
        return "know"
    if code.startswith("3"):
        return "value"
    start = " ".join(MARKS.sub("", text).lower().split()[:4]) + " "
    at = [(found.start(), n) for n, (_, words) in enumerate(KINDS) if (found := re.search(rf"(?<!\w)(?:{words})", start))]
    return KINDS[min(at)[1]][0] if at else "make"


# Questions for the instructor's own thinking. They never go into the report. {} is the name of an assessment that measures the outcome.
ASK_EN = {
    "one": "Only {} measures this outcome. Would a smaller measure before it have shown you earlier who needed help?",
    "missed": (
        "Where did the answers usually stop: at knowing the idea, at choosing how to begin, or at finishing the work?",
        "Did students practise this kind of task, with comments on their work, before {}?",
        "Was the difficulty in this outcome itself, or in something that students should have known before the course?",
    ),
    "any": (
        "Which question of {} asks for this outcome alone, and which mixes it with something else?",
        "If you could change one question in {} that measures this outcome, which would it be, and why?",
        "Would another instructor give the same marks to the answers in {} that measure this outcome?",
        "Which mistake did you correct most often here, and when in the term did you first see it?",
    ),
}
ASK_AR = {
    "one": "لا يقيس هذا الناتج إلا «{}». هل كان قياس أصغر قبله سيُظهر مبكرًا من يحتاج إلى مساعدة؟",
    "missed": (
        "أين كانت الإجابات تتوقف غالبًا: عند معرفة الفكرة، أم عند اختيار طريقة البدء، أم عند إكمال العمل؟",
        "هل تدرّب الطلاب على هذا النوع من المهام مع ملاحظات على عملهم قبل «{}»؟",
        "هل كانت الصعوبة في هذا الناتج نفسه، أم في شيء كان ينبغي أن يعرفه الطلاب قبل المقرر؟",
    ),
    "any": (
        "أي أسئلة «{}» يقيس هذا الناتج وحده، وأيها يخلطه بغيره؟",
        "لو أمكنك تغيير سؤال واحد يقيس هذا الناتج في «{}»، فأي سؤال تختار، ولماذا؟",
        "هل سيعطي أستاذ آخر الدرجات نفسها للإجابات التي تقيس هذا الناتج في «{}»؟",
        "ما الخطأ الذي صححته أكثر من غيره في هذا الناتج، ومتى لاحظته أول مرة في الفصل؟",
    ),
}
