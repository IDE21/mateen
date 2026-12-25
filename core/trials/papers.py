"""Exam papers in layouts that instructors use. Each comes with its key: (marks, words of the question).

A key was written with its paper, before Mateen read it. Level 1: ten common layouts. Level 2: ten awkward ones.
Level 3: papers put together at random from the same habits, with numbers that are not marks scattered in the text.
"""

import random

from docx import Document
from docx.enum.text import WD_BREAK


def _doc(*lines):
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    return doc


def _table(doc, rows):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = "Table Grid"
    for row in rows:
        for cell, value in zip(t.add_row().cells, row, strict=True):
            cell.text = value


def english_words():
    return _doc("Midterm exam", "Answer all questions.", "Question 1 (10 marks): Define a process and a thread.", "Give one example of each.",
                "Question 2 (6 marks): Compare paging with segmentation.", "Question 3 (14 marks): Schedule the jobs below with round robin, quantum 4 ms."), [
        ("10", "process and a thread"), ("6", "paging with"), ("14", "round robin")]  # fmt: skip


def arabic_words():
    return _doc("الاختبار النصفي", "السؤال الأول: (١٠ درجات)", "عرّف التسويق واذكر عناصره الأربعة.", "السؤال الثاني: (٨ درجات)", "قارن بين السوق المستهدف والسوق الكلي.",
                "السؤال الثالث: (١٢ درجة)", "حلّل حالة الشركة التالية في ٣٠ سطرًا."), [("10", "عرّف التسويق"), ("8", "السوق المستهدف"), ("12", "حالة الشركة")]  # fmt: skip


def square_brackets():
    return _doc("Q1. State Ohm's law. [5]", "Q2. Find the current in a 10 ohm resistor at 20 V. [7]", "Q3. Derive the time constant of an RC circuit. [8]"), [
        ("5", "Ohm's law"), ("7", "10 ohm"), ("8", "RC circuit")]  # fmt: skip


def table_of_questions():
    doc = _doc("Midterm exam")
    _table(doc, [("No.", "Question", "Marks"), ("1", "List the parts of a cell.", "4"), ("2", "Explain osmosis in 5 lines.", "6"), ("3", "Label the diagram.", "10"), ("", "Total", "20")])
    return doc, [("4", "parts of a cell"), ("6", "osmosis"), ("10", "Label the")]


def automatic_list():
    doc = _doc("Midterm exam", "Time: 60 minutes")
    for text in ("Write a function that reverses a list. (4 points)", "What does it cost in time and memory? (3 points)", "Rewrite it without extra memory. (8 points)"):
        doc.add_paragraph(text, style="List Number")
    return doc, [("4", "reverses a list"), ("3", "time and memory"), ("8", "without extra")]


def choices_marked_once():
    doc = _doc("Section A: Multiple choice questions (2 marks each)")
    for n, text in enumerate(("Which layer routes packets?", "Which port does HTTPS use?", "Which address is private?"), 1):
        for line in (f"{n}. {text}", "A) The first", "B) The second", "C) The third", "D) The fourth"):
            doc.add_paragraph(line)
    return doc, [("2", "routes packets"), ("2", "HTTPS"), ("2", "private")]


def parts():
    return _doc("Question 1: A patient has a blood pressure of 90/60.", "a) Name the condition. (3 marks)", "b) Plan the first 15 minutes of care. (7 marks)",
                "Question 2: Explain hand hygiene. (5 marks)"), [("3", "Name the condition"), ("7", "first 15 minutes"), ("5", "hand hygiene")]  # fmt: skip


def marks_at_the_right():
    return _doc("1) What is depreciation?\t\t3 marks", "2) A machine costs 50000 and lasts 5 years. Find the yearly charge.\t\t7 marks",
                "3) Post the entry to the ledger.\t\t10 marks"), [("3", "depreciation"), ("7", "50000"), ("10", "ledger")]  # fmt: skip


def arabic_short():
    return _doc("س١/ ما المقصود بالقيمة الحالية؟ (٥ درجات)", "س٢/ احسب القيمة الحالية لمبلغ ٥٠٠٠ ريال بعد ٣ سنوات. (١٠ درجات)", "س٣/ علّل: يفضّل المستثمر الاستلام اليوم. (٥ درجات)"), [
        ("5", "المقصود بالقيمة"), ("10", "5000|٥٠٠٠"), ("5", "علّل")]  # fmt: skip


def cover_page():
    doc = _doc("Midterm exam", "Student name: ________", "Instructions:", "Write clearly.", "Calculators are allowed.")
    _table(doc, [("Question", "Marks", "Score"), ("Q1", "12", ""), ("Q2", "8", ""), ("Total", "20", "")])
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    for line in ("Question 1 (12 marks)", "Prove that the sum of two even numbers is even.", "Question 2 (8 marks)", "Solve x + 5 = 12."):
        doc.add_paragraph(line)
    return doc, [("12", "even numbers"), ("8", "x + 5")]


def sections_restart():
    doc = _doc("Section A: Short answers (2 marks each)", "1. Define demand.", "2. Define supply.", "Section B: Problems (8 marks each)", "1. Find the balance when P = 10.", "2. Draw the effect of a tax of 3 riyals.")
    return doc, [("2", "Define demand"), ("2", "Define supply"), ("8", "Find the balance"), ("8", "effect of a tax")]


def roman_parts():
    return _doc("Question One [Total: 20 marks]", "Read the case of a small clinic.", "(i) Name three risks. (6 marks)", "(ii) Rank them. (4 marks)", "(iii) Write a plan for the first risk. (10 marks)"), [
        ("6", "three risks"), ("4", "Rank them"), ("10", "Write a plan")]  # fmt: skip


def mark_on_its_own_line():
    return _doc("السؤال الأول", "اشرح دورة حياة النظام.", "الدرجة: ٥", "السؤال الثاني", "ارسم مخطط الكيانات لمكتبة.", "الدرجة: ١٥"), [("5", "دورة حياة"), ("15", "مخطط الكيانات")]


def score_boxes():
    return _doc("Q1) Explain polymorphism.        ____/5", "Q2) Trace the program and write its output.        ____/10", "Q3) Correct the errors in the class.        ____/5"), [
        ("5", "polymorphism"), ("10", "Trace the program"), ("5", "Correct the errors")]  # fmt: skip


def halves():
    return _doc("Q1. Name the capital of the province. (½ mark)", "Q2. Name two rivers. (1.5 marks)", "Q3. Draw the map. (2½ marks)"), [("0.5", "capital"), ("1.5", "rivers"), ("2.5", "Draw the map")]


def marks_in_arabic_words():
    return _doc("السؤال الأول (خمس درجات)", "عرّف المحاسبة.", "السؤال الثاني (عشر درجات)", "سجّل قيود اليومية التالية.", "السؤال الثالث (ثلاث درجات)", "اذكر الفرق بين المدين والدائن.", "السؤال الرابع (درجتان)", "ما الميزانية؟"), [
        ("5", "عرّف المحاسبة"), ("10", "قيود اليومية"), ("3", "المدين والدائن"), ("2", "ما الميزانية")]  # fmt: skip


def true_or_false():
    doc = _doc("السؤال الأول: ضع علامة صح أو خطأ (درجة لكل فقرة)", "السؤال الثاني (٦ درجات)", "اشرح مبدأ الحيطة والحذر.")
    t = doc.add_table(rows=0, cols=2)
    for text in ("الأصول تساوي الخصوم زائد حقوق الملكية.", "المصروف يزيد حقوق الملكية.", "القيد المزدوج له طرفان.", "المخزون من الأصول الثابتة."):
        t.add_row().cells[0].text = text
    doc.paragraphs[0]._p.addnext(t._tbl)
    return doc, [("4", "صح أو خطأ"), ("6", "الحيطة")]


def two_exams():
    doc = Document()
    for title, rows in (("Midterm exam", (("5", "Define an array"), ("10", "Merge two sorted arrays"))), ("Final exam", (("15", "Balance the tree"), ("25", "Find the shortest path")))):
        doc.add_heading(title, 1)
        for n, (marks, text) in enumerate(rows, 1):
            doc.add_paragraph(f"Question {n} ({marks} marks): {text}.")
    return doc, [("5", "Define an array"), ("10", "Merge two"), ("15", "Balance the"), ("25", "shortest path")]


def bilingual():
    return _doc("Question 1 / السؤال الأول (5 marks / ٥ درجات)", "Define inflation.", "عرّف التضخم.", "Question 2 / السؤال الثاني (15 marks / ١٥ درجة)", "Explain its effect on savings.", "اشرح أثره على المدخرات."), [
        ("5", "Define inflation"), ("15", "effect on savings")]  # fmt: skip


def marks_before():
    return _doc("(6 marks) Q1. Describe the water cycle.", "(9 marks) Q2. Calculate the flow in a pipe of 50 mm.", "(5 marks) Q3. Name two sources of error."), [
        ("6", "water cycle"), ("9", "50 mm"), ("5", "sources of error")]  # fmt: skip


LEVELS = {
    1: (english_words, arabic_words, square_brackets, table_of_questions, automatic_list, choices_marked_once, parts, marks_at_the_right, arabic_short, cover_page),
    2: (sections_restart, roman_parts, mark_on_its_own_line, score_boxes, halves, marks_in_arabic_words, true_or_false, two_exams, bilingual, marks_before),
}

TEXTS = {
    "en": ("Explain how {n} points in the plane form a hull", "A tank holds {n} litres at 30 degrees. Find its mass", "Since {y}, prices rose by {n}%. Discuss why",
           "Write a loop that prints the first {n} squares", "Compare version 3.{n} with the one before it", "Convert {n} km to miles and show the steps",
           "A team of {n} members misses a deadline. Advise its leader", "Test the claim that the mean is {n} at the 0.05 level"),
    "ar": ("اشرح كيف تؤثر زيادة قدرها {n}٪ على الطلب", "خزان سعته {n} لترًا عند ٣٠ درجة مئوية، احسب كتلته", "منذ عام {y} تغيّر النظام. ناقش السبب",
           "اكتب برنامجًا يطبع أول {n} مربعات", "فريق من {n} أعضاء تأخر عن موعده. بماذا تنصح قائده", "حوّل {n} كم إلى أميال مع الخطوات"),
}  # fmt: skip
ORDINALS = "الأول الثاني الثالث الرابع الخامس السادس السابع الثامن".split()
ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def random_paper(seed: int):
    """One numbering and one way of writing marks for the paper, as an instructor has. Every fourth question has parts."""
    rng = random.Random(seed)
    language = rng.choice(("en", "ar"))
    arabic = language == "ar"
    digits = (lambda s: str(s).translate(ARABIC)) if arabic and rng.random() < 0.6 else str
    word = (lambda m: "درجات" if 3 <= m <= 10 else "درجة") if arabic else (lambda m: rng.choice(("marks", "points")) if m > 1 else "mark")
    number = rng.choice((lambda n: f"السؤال {ORDINALS[n - 1]}:", lambda n: f"س{digits(n)}:", lambda n: f"{digits(n)}-")) if arabic else \
        rng.choice((lambda n: f"Question {n}:", lambda n: f"Q{n}.", lambda n: f"{n})"))  # fmt: skip
    style = rng.choice(("end", "head", "bracket", "box"))
    marked = {
        "end": lambda text, m: [f"{text}. ({digits(m)} {word(m)})"], "head": lambda text, m: [f"({digits(m)} {word(m)})", f"{text}."],
        "bracket": lambda text, m: [f"{text}. [{digits(m)}]"], "box": lambda text, m: [f"{text}.    ___/{digits(m)}"],
    }[style]  # fmt: skip
    doc, key = Document(), []
    doc.add_paragraph("الاختبار النصفي" if arabic else "Midterm exam")
    doc.add_paragraph(f"الزمن: {digits(90)} دقيقة" if arabic else "Time allowed: 90 minutes")
    texts = rng.sample(TEXTS[language], rng.randint(3, 6))
    for n, text in enumerate(texts, 1):
        text = text.format(n=digits(rng.randint(2, 60)), y=digits(rng.randint(1990, 2025)))
        marks = rng.randint(2, 20)
        if style != "head" and rng.random() < 0.25:
            doc.add_paragraph(f"{number(n)} {'اقرأ الحالة ثم أجب' if arabic else 'Read the case, then answer'}.")
            for letter, m in zip("أب" if arabic else "ab", (marks, marks + 1), strict=True):
                half = f"{text} ({'الجزء' if arabic else 'part'} {letter})"
                doc.add_paragraph(f"{letter}) {marked(half, m)[0]}")
                key.append((str(m), half))
            continue
        first, *rest = marked(text, marks)
        for line in (f"{number(n)} {first}", *rest):
            doc.add_paragraph(line)
        key.append((str(marks), text))
    return doc, key


def mixed_paper(seed: int):
    """Level 4. The habit changes from one question to the next, sections restart the numbers, and some papers contradict themselves.

    A mark of None in the key means that the paper itself is wrong or unclear: only a warning is right.
    """
    rng = random.Random(seed)
    arabic = rng.random() < 0.5
    language = "ar" if arabic else "en"
    unit = lambda m: ("درجات" if 3 <= m <= 10 else "درجة") if arabic else "marks"
    words = {3: "ثلاث", 4: "أربع", 5: "خمس", 6: "ست", 7: "سبع", 8: "ثماني", 9: "تسع", 10: "عشر"} if arabic else \
        {3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}  # fmt: skip
    marks_as = [
        lambda m: f"({m} {unit(m)})", lambda m: f"[{m} {unit(m)}]", lambda m: f"({words[m]} {unit(m)})", lambda m: f"({unit(m)}: {m})" if not arabic else f"(الدرجة: {m})",
        lambda m: f"....../{m}", lambda m: f"({m} marks / {m} {'درجات' if m <= 10 else 'درجة'})",
    ]  # fmt: skip
    start = (lambda n: f"السؤال {ORDINALS[n - 1]}: ") if arabic else (lambda n: f"Question {n}: ")
    doc, key = Document(), []
    doc.add_paragraph("الاختبار النهائي" if arabic else "Final exam")
    if rng.random() < 0.3:
        doc.add_paragraph("أجب عن جميع الأسئلة التالية" if arabic else "Answer all the questions below")
    texts = [t.format(n=rng.randint(2, 60), y=rng.randint(1990, 2025)) for t in rng.sample(TEXTS[language], 6)]
    n = 0
    for text in texts[: rng.randint(3, 6)]:
        n += 1
        m, kind = rng.randint(3, 10), rng.choice(("plain", "plain", "next line", "parts", "roman", "table", "twice", "no marks", "wrong sum", "code"))
        say = rng.choice(marks_as)
        if kind == "plain":
            doc.add_paragraph(f"{start(n)}{text} {say(m)}")
            key.append((str(m), text))
        elif kind == "next line":
            doc.add_paragraph(f"{start(n)}{say(m)}")
            doc.add_paragraph(text)
            key.append((str(m), text))
        elif kind in ("parts", "roman", "wrong sum"):
            whole = m + 4 + (3 if kind == "wrong sum" else 0)
            doc.add_paragraph(f"{start(n)}({whole} {unit(whole)}) {'أجب عما يلي' if arabic else 'Answer the parts'}")
            for label, part, one in zip(("(i)", "(ii)") if kind == "roman" else ("أ-", "ب-") if arabic else ("a.", "b."), (f"{text} #1", f"{text} #2"), (m, 4), strict=True):
                doc.add_paragraph(f"{label} {part} {say(one)}")
                key.append((None if kind == "wrong sum" else str(one), part))
        elif kind == "table":
            doc.add_paragraph(f"{start(n)}{text} {say(m)}")
            _table(doc, [("X", "Y"), (str(rng.randint(1, 99)), str(rng.randint(1, 99)))])
            key.append((str(m), text))
        elif kind == "twice":  # two different marks and nothing to tell which is right
            doc.add_paragraph(f"{start(n)}{text} ({m} {unit(m)}) ({m + 2} {unit(m + 2)})")
            key.append((None, text))
        elif kind == "no marks":
            doc.add_paragraph(f"{start(n)}{text}")
            key.append((None, text))
        else:
            doc.add_paragraph(f"{start(n)}{text} {say(m)}")
            for line in ("for i in range(10):", "    total = total / 2", "print(total)"):
                doc.add_paragraph(line)
            key.append((str(m), text))
    return doc, key


# --- Level 5: habits of real papers that no rule of Mateen was written for. The first reading was 26 of 36, every miss flagged.


def question_in_brackets():
    return _doc("Question (1) – (4 marks)", "State the law of demand.", "Question (2) – (6 marks)", "Draw a demand curve."), [("4", "law of demand"), ("6", "demand curve")]


def capitals():
    return _doc("QUESTION ONE: (10 MARKS)", "Explain the role of the kidney.", "QUESTION TWO: (15 MARKS)", "Trace blood through the heart."), [("10", "kidney"), ("15", "blood through")]


def one_table_each():
    doc = _doc("Final exam")
    for a, b in (("Q1: Define a relation and a key.", "5 marks"), ("Q2: Normalise the table to 3NF.", "15 marks")):
        _table(doc, [(a, b)])
        doc.add_paragraph("")
    return doc, [("5", "relation and a key"), ("15", "3NF")]


def marks_only_on_the_cover():
    doc = _doc("Final exam")
    _table(doc, [("Question", "Mark", "Student's mark"), ("Q1", "12", ""), ("Q2", "18", ""), ("Total", "30", "")])
    for line in ("Question 1:", "Write the Java class for a stack.", "Question 2:", "Trace the calls of the method below."):
        doc.add_paragraph(line)
    return doc, [("12", "Java class"), ("18", "Trace the calls")]


def twenty_choices_as_one():
    doc = _doc("Q1: Choose the correct answer. (10 marks)")
    for n in range(1, 21):
        doc.add_paragraph(f"{n}. Statement number {n * 3} about nursing care is")
        doc.add_paragraph("a. true   b. false   c. unknown")
    doc.add_paragraph("Q2: Write a care plan. (10 marks)")
    return doc, [("10", "Choose the correct"), ("10", "care plan")]


def outcome_with_marks():
    return _doc("Q1 [CLO 1.1, 5 marks] Define ethics.", "Q2 [CLO 2.1, 10 marks] Judge the case below."), [("5", "Define ethics"), ("10", "Judge the case")]


def answer_space_and_good_luck():
    return _doc("السؤال الأول (٤ درجات):", "اذكر أركان العقد.", "................................", "................................", "السؤال الثاني (٦ درجات):", "حلل القضية التالية.", "................................",
                "المجموع: ١٠ درجات", "انتهت الأسئلة، مع تمنياتي لكم بالتوفيق"), [("4", "أركان العقد"), ("6", "حلل القضية")]  # fmt: skip


def short_units():
    return _doc("Q1- Name three muscles. (3 pts)", "Q2- Describe a reflex arc. (7pts)", "Q3- Compare two tissues. (5M)"), [("3", "muscles"), ("7", "reflex"), ("5", "two tissues")]


def with_a_bonus():
    return _doc("Question 1 (20 marks): Design the schema.", "Bonus question (2 marks): Add an index and say why."), [("20", "Design the schema"), (None, "Add an index")]


def table_with_part_rows():
    doc = _doc("Final exam")
    _table(doc, [("Q", "Question", "CLO", "Marks"), ("1-a", "Define latency.", "1.1", "2"), ("1-b", "Compute the delay for 3 hops.", "2.1", "6"), ("2", "Design a subnet plan.", "2.1", "12"), ("Total", "", "", "20")])
    return doc, [("2", "latency"), ("6", "3 hops"), ("12", "subnet plan")]


def marks_said_in_words_and_number():
    return _doc("السؤال الأول: عرّف الإدارة. (٥) درجات", "السؤال الثاني: قارن بين المركزية واللامركزية. (١٠) درجات"), [("5", "عرّف الإدارة"), ("10", "المركزية")]


def choose_three():
    return _doc("Answer any two questions.", "Q1. Discuss motivation. (10 marks)", "Q2. Discuss leadership. (10 marks)", "Q3. Discuss planning. (10 marks)"), [(None, "motivation"), (None, "leadership"), (None, "planning")]


def letters_as_marks():
    return _doc("1. A car speeds up from 0 to 100 in 5 s. Find a. [4]", "2. What is 3 / 4 of 20? [2]", "3. Date the event of year 1932. [1]"), [("4", "speeds up"), ("2", "3 / 4"), ("1", "1932")]


def section_totals():
    return _doc("Part One: Theory (Total 10 marks)", "1. Define risk. (4 marks)", "2. Define return. (6 marks)", "Part Two: Practice (Total 20 marks)", "1. Price the bond. (8 marks)", "2. Value the share. (12 marks)"), [
        ("4", "Define risk"), ("6", "Define return"), ("8", "Price the bond"), ("12", "Value the share")]  # fmt: skip


def marks_at_the_end_of_all_parts():
    return _doc("Question 1:", "a) Define entropy.", "b) Give its unit.", "(6 marks)", "Question 2:", "Prove the second law.", "(9 marks)"), [("6", "entropy"), ("9", "second law")]


def cover_in_a_row():
    doc = _doc("Final exam")
    _table(doc, [("Question", "1", "2", "3", "Total"), ("Marks", "10", "5", "15", "30"), ("Score", "", "", "", "")])
    for line in ("Q1: Explain recursion.", "Q2: Name two sorts.", "Q3: Write a search. (20 marks)"):
        doc.add_paragraph(line)
    return doc, [("10", "recursion"), ("5", "two sorts"), (None, "Write a search")]  # the cover says 15 and the question 20


LEVELS[5] = (cover_in_a_row, question_in_brackets, capitals, one_table_each, marks_only_on_the_cover, twenty_choices_as_one, outcome_with_marks, answer_space_and_good_luck, short_units,
             with_a_bonus, table_with_part_rows, marks_said_in_words_and_number, choose_three, letters_as_marks, section_totals, marks_at_the_end_of_all_parts)  # fmt: skip
