"""An empty course report form with the layout of the official one, drawn here: no form of anyone else is in this repository."""

from copy import deepcopy

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

W14 = 'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"'
WORDS = {
    "en": {
        "about": [("Course Title:", "Course Code:"), ("Department:", "Program:"), ("College:",), ("Institution:",), ("Academic Year:", "Semester:"),
                  ("Course Instructor:", "Course Coordinator:"), ("Location:", "Number of Section(s):"), ("Number of Students (Starting the Course):",),
                  ("Number of Students (Completed the Course):",), ("Report Date:",)],
        "status": ["Denied Entry", "In Progress", "Incomplete", "Pass", "Fail", "Withdrawn"], "letters": "A+ A B+ B C+ C D+ D F".split(),
        "grades": ("Grades", "Status Distributions", "Number of Students", "Percentage"),
        "heads": ("A. Student Results", "1. Grade Distribution", "2. Comment on Student Grades", "Including particular factors", "B. Course Learning Outcomes", "2. Recommendations",
                  "C. Topics not covered.", "D. Improvement Actions from Last Offering", "E. Overall Student Evaluation and Comments:", "F. Course Improvement Plan (if any)"),
        "clos": ("Course Learning Outcomes (CLOs)", "Related PLOs Code", "Assessment Methods", "Assessment Results", "Comment on Assessment Results", "Targeted Level", "Actual Level"),
        "domains": ("Knowledge and Understanding:", "Skills:", "Values, autonomy, and responsibility"),
        "topics": ("Topic", "Reason for Not Covering/Discrepancies", "Extent of their Impact on Learning Outcomes", "Compensating Action"),
        "last": ("Action", "Percentage of Achievement", "Comments"), "plan": ("Recommendations", "Actions", "Needed Support"),
    },
    "ar": {
        "about": [("اسم المقرر:", "رمز المقرر:"), ("القسم العلمي:", "البرنامج الأكاديمي:"), ("الكلية:",), ("المؤسسة:",), ("العام الدراسي:", "الفصل الدراسي:"),
                  ("أستاذ المقرر:", "منسق المقرر:"), ("مكان تقديم المقرر:", "عدد الشعب:"), ("عدد الطلاب (الذين بدأوا المقرر):",),
                  ("عدد الطلاب (الذين أنهوا المقرر):",), ("تاريخ إعداد التقرير:",)],
        "status": ["محروم", "مستمر", "غير مكتمل", "ناجح", "راسب", "منسحب"], "letters": "أ+ أ ب+ ب ج+ ج د+ د هـ".split(),
        "grades": ("التقديرات", "توزيع الحالات", "عدد الطلاب", "النسبة المئوية"),
        "heads": ("أ. نتائج الطلاب", "1. توزيع التقديرات", "2. التعليق على نتائج الطلاب", "متضمنًا العوامل", "ب. نواتج التعلم للمقرر", "2. التوصيات:",
                  "ج. الموضوعات التي لم يتم تغطيتها", "د. خطط التحسين من المرة الماضية", "هـ. التقييم العام للطلاب ومقترحاتهم", "و. خطة تطوير المقرر (إن وجدت)"),
        "clos": ("نواتج تعلم المقرر", "رمز ناتج التعلم المرتبط من البرنامج", "طرق التقييم", "نتيجة التقييم", "التعليق على نتائج القياس", "المستوى المستهدف", "المستوى الفعلي"),
        "domains": ("المعرفة والفهم", "المهارات", "القيم والاستقلالية والمسؤولية"),
        "topics": ("الموضوعات", "أسباب الاختلاف/عدم التغطية", "مدى تأثيرها على مخرجات التعلم", "الإجراءات التعويضية"),
        "last": ("تعليق", "ما تم تحقيقه (نسبة مئوية)", "التحسين"), "plan": ("التوصيات", "الإجراءات", "الدعم المطلوب"),
    },
}  # fmt: skip


def _control(text: str):
    return parse_xml(f'<w:sdt {nsdecls("w")}><w:sdtPr><w:showingPlcHdr/></w:sdtPr><w:sdtContent><w:r><w:rPr><w:rStyle w:val="PlaceholderText"/></w:rPr><w:t>{text}</w:t></w:r></w:sdtContent></w:sdt>')


def _box():
    return parse_xml(f'<w:sdt {nsdecls("w")} {W14}><w:sdtPr><w14:checkbox><w14:checked w14:val="0"/></w14:checkbox></w:sdtPr><w:sdtContent><w:r><w:t>☐</w:t></w:r></w:sdtContent></w:sdt>')


def _table(doc, rows, merges=()):
    t = doc.add_table(len(rows), max(len(r) for r in rows))
    for (r0, c0), (r1, c1) in merges:
        t.cell(r0, c0).merge(t.cell(r1, c1))
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            if text:
                t.cell(r, c).paragraphs[0].text = text
    return t


def make_form(path, tongue="en", edit=lambda doc: None):
    w, doc = WORDS[tongue], Document()
    about = doc.add_table(len(w["about"]), 2)
    for r, labels in enumerate(w["about"]):
        if len(labels) == 1:
            about.cell(r, 0).merge(about.cell(r, 1))
        for c, label in enumerate(labels):
            p = about.cell(r, c).paragraphs[0]
            p.add_run(label[:-1]).bold = True
            p.add_run(":  ")
            if r == 6 and c == 0:
                for name in ("Main campus ", "  branch ") if tongue == "en" else ("المقر الرئيس ", "  فرع ..."):
                    p._p.append(_box()) if tongue == "ar" else None
                    p.add_run(name)
                    p._p.append(_box()) if tongue == "en" else None
            elif tongue == "ar":
                p.add_run("اكتب هنا")
            elif label not in ("Semester:", "Course Coordinator:", "Number of Section(s):"):
                p._p.append(_control(f"Enter {label[:-1]}."))
    h = [lambda n=n: doc.add_paragraph(w["heads"][n]) for n in range(10)]
    h[0](), h[1]()
    grades, states, number, share = w["grades"]
    _table(doc, [["", grades, *[""] * 8, states, *[""] * 5], ["", *w["letters"], *w["status"]], [number, *[""] * 15], [share, *[""] * 15]], [((0, 1), (0, 9)), ((0, 10), (0, 15)), ((0, 0), (1, 0))])
    h[2](), h[3]()
    doc.add_table(1, 1)
    h[4]()
    clo, plo, methods, result, comment, target, actual = w["clos"]
    rows, merges = [[clo, "", plo, methods, result, "", comment], ["", "", "", "", target, actual, ""]], [((0, 0), (1, 1)), ((0, 2), (1, 2)), ((0, 3), (1, 3)), ((0, 4), (0, 5)), ((0, 6), (1, 6))]
    for n, domain in enumerate(w["domains"], 1):
        merges.append(((len(rows), 1), (len(rows), 6)))
        rows += [[str(n), domain], [f"{n}.1"], [f"{n}.2"], ["...."]]
    _table(doc, rows, merges)
    h[5]()
    doc.add_table(1, 1)
    h[6]()
    _table(doc, [w["topics"], *[[""] * 4] * 4])
    for n, key in ((7, "last"), (9, "plan")):
        h[n]()
        _table(doc, [w[key], [""] * 3, *[[""] * 3] * 3], [((0, c), (1, c)) for c in range(3)])
        if n == 7:
            h[8]()
            doc.add_table(1, 1)
    if tongue == "ar":
        for p in doc.element.body.iter(qn("w:p")):
            p.get_or_add_pPr().append(deepcopy(parse_xml(f"<w:bidi {nsdecls('w')}/>")))
    edit(doc)
    doc.save(path)
    return path
