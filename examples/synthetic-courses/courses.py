"""Three invented courses, with the outcome of every question decided before Mateen saw them.

Papers are written the way instructors write them, not the way Mateen reads best. A str is a paragraph, a list is a table.
Items: (paper, marks, outcome, words that only this question has). Nothing here imports mateen.
"""

EN = {
    "domains": {"knowledge": "Knowledge and understanding", "skills": "Skills", "values": "Values, autonomy, and responsibility"},
    "facts": ("Course Title", "Course Code", "Program", "Department", "College", "Institution"),
    "clos": ("Code", "Course Learning Outcomes", "Code of PLOs aligned with the program", "Teaching Strategies", "Assessment Methods"),
    "assessments": ("No", "Assessment Activities", "Assessment timing (in week no)", "Percentage of Total Assessment Score"),
    "mark": "SYNTHETIC EXAMPLE - invented course and students. Not a real record and not an official form.",
}
AR = {
    "domains": {"knowledge": "المعرفة والفهم", "skills": "المهارات", "values": "القيم والاستقلالية والمسؤولية"},
    "facts": ("اسم المقرر", "رمز المقرر", "البرنامج", "القسم العلمي", "الكلية", "المؤسسة"),
    "clos": ("الرمز", "نواتج التعلم للمقرر", "رمز ناتج التعلم المرتبط بالبرنامج", "استراتيجيات التدريس", "طرق التقييم"),
    "assessments": ("م", "أنشطة التقييم", "توقيت التقييم (الأسبوع)", "النسبة من إجمالي درجة التقييم"),
    "mark": "مثال مصطنع: مقرر وطلاب من الخيال. ليس سجلًا حقيقيًا ولا نموذجًا رسميًا.",
}

COURSES = {
    "management-ar": dict(
        words=AR, seed=11, size=36,
        facts=("مبادئ الإدارة", "إدر 101", "إدارة الأعمال", "قسم افتراضي", "كلية افتراضية", "جامعة افتراضية (مصطنعة)"),
        clos={
            "1.1": ("knowledge", "يوضح المفاهيم الأساسية للإدارة ووظائفها الأربع", "ع1", 75, "الاختبار القصير، الاختبار النصفي، الاختبار النهائي"),
            "1.2": ("knowledge", "يصف المدارس الفكرية في الإدارة وأبرز إسهاماتها", "ع2", 70, "الاختبار القصير، الاختبار النصفي، الاختبار النهائي"),
            "2.1": ("skills", "يحلل البيئة الداخلية والخارجية للمنظمة باستخدام نموذج SWOT", "م1", 70, "الاختبار النصفي، المشروع الجماعي"),
            "2.2": ("skills", "يعد خطة تشغيلية بأهداف قابلة للقياس لمنظمة صغيرة", "م2", 65, "المشروع الجماعي، الاختبار النهائي"),
            "2.3": ("skills", "يقارن بين الهياكل التنظيمية ويختار الأنسب منها لحالة معطاة", "م3", 65, "الاختبار النهائي"),
            "3.1": ("values", "يلتزم بأخلاقيات العمل ويتعاون بفاعلية ضمن فريق", "ق1", 80, "المشروع الجماعي"),
        },
        assessments={"اختبار قصير": 10, "اختبار نصفي": 25, "مشروع جماعي": 20, "اختبار نهائي": 45},
        papers={
            "الاختبار القصير": ("اختبار قصير", [
                "مبادئ الإدارة - الاختبار القصير", "الاسم: ....................    الرقم: ....................",
                "السؤال الأول: عرّف الإدارة واذكر وظائفها الأربع. (5 درجات)",
                "السؤال الثاني: اذكر مبدأين من مبادئ هنري فايول واشرح كل واحد منهما. (5 درجات)",
            ]),
            "الاختبار النصفي": ("اختبار نصفي", [
                "الاختبار النصفي", "الزمن: ساعة ونصف. أجب عن جميع الأسئلة.",
                "السؤال الأول: اختر الإجابة الصحيحة، كل فقرة بدرجتين: (10 درجات)",
                "1- الوظيفة التي تحدد الأهداف وطرق الوصول إليها هي:", "أ- التخطيط     ب- التنظيم     ج- التوجيه     د- الرقابة",
                "2- مقارنة الأداء الفعلي بالمعايير من أعمال:", "أ- التنظيم     ب- الرقابة     ج- التوجيه     د- التخطيط",
                "3- توزيع المهام والصلاحيات على الموظفين يسمى:", "أ- الرقابة     ب- التخطيط     ج- التنظيم     د- التحفيز",
                "4- تحقيق الهدف بأقل الموارد هو:", "أ- الفاعلية     ب- الكفاءة     ج- المركزية     د- التفويض",
                "5- المدير الذي يضع التوجه العام للمنظمة ينتمي إلى الإدارة:", "أ- العليا     ب- الوسطى     ج- الإشرافية     د- الفنية",
                "السؤال الثاني: قارن بين مدرسة الإدارة العلمية ومدرسة العلاقات الإنسانية من حيث نظرتهما إلى العامل. (8 درجات)",
                "السؤال الثالث: اقرأ الحالة التالية ثم أجب: (12 درجة)",
                "مقهى صغير قرب جامعة، يعرف زبائنه بالاسم، لكنه يعتمد على مورد واحد. افتُتح بجواره فرع لسلسلة كبيرة، وأعلنت الجامعة عن مبنى جديد خلفه.",
                "أ) حدد نقطة قوة ونقطة ضعف داخل المقهى مع التعليل. (6 درجات)",
                "ب) حدد فرصة وتهديدًا من خارج المقهى مع التعليل. (6 درجات)",
            ]),
            "تقييم المشروع الجماعي": ("مشروع جماعي", [
                "المشروع الجماعي: تختار كل مجموعة منظمة محلية صغيرة.",
                [["البند", "الوصف", "الدرجة"], ["1", "تحليل نقاط القوة والضعف والفرص والتهديدات للمنظمة", "8"],
                 ["2", "الخطة المقترحة للأشهر الستة القادمة وأهدافها ومؤشراتها", "6"],
                 ["3", "تقاسم العمل بين الأعضاء والالتزام بالمواعيد وتوثيق المصادر", "6"], ["", "المجموع", "20"]],
            ]),
            "الاختبار النهائي": ("اختبار نهائي", [
                "الاختبار النهائي", "أجب عن الأسئلة التالية:",
                "السؤال الأول (8 درجات)", "ضع علامة (صح) أو (خطأ) أمام كل عبارة:",
                "1. اهتم فريدريك تايلور بدراسة الوقت والحركة. (    )", "2. أثبتت تجارب هوثورن أن الأجر هو الدافع الوحيد للعامل. (    )",
                "3. ارتبطت البيروقراطية باسم ماكس فيبر. (    )", "4. ترى المدرسة الموقفية أن هناك طريقة مثلى واحدة لكل المنظمات. (    )",
                "السؤال الثاني (8 درجات)", "اشرح الفرق بين المستويات الإدارية الثلاثة وما يحتاجه كل مستوى من مهارات.",
                "السؤال الثالث (12 درجة)", "شركة توصيل تعمل في ثلاث مدن وتقدم خدمتين مختلفتين. هل تقترح لها الشكل الوظيفي أم القطاعي أم المصفوفي؟ علّل.",
                "السؤال الرابع (12 درجة)", "مكتبة صغيرة تريد زيادة مبيعاتها خلال ثلاثة أشهر. اكتب لها هدفين يمكن قياسهما، والأنشطة والمسؤول والمدة لكل هدف.",
            ]),
        },
        items=[
            ("اختبار قصير", 5, "1.1", "عرّف الإدارة"), ("اختبار قصير", 5, "1.2", "هنري فايول"),
            ("اختبار نصفي", 10, "1.1", "كل فقرة بدرجتين"), ("اختبار نصفي", 8, "1.2", "العلاقات الإنسانية"),
            ("اختبار نصفي", 6, "2.1", "نقطة قوة"), ("اختبار نصفي", 6, "2.1", "فرصة وتهديدًا"),
            ("مشروع جماعي", 8, "2.1", "تحليل نقاط القوة"), ("مشروع جماعي", 6, "2.2", "للأشهر الستة"), ("مشروع جماعي", 6, "3.1", "تقاسم العمل"),
            ("اختبار نهائي", 8, "1.2", "تجارب هوثورن"), ("اختبار نهائي", 8, "1.1", "المستويات الإدارية"),
            ("اختبار نهائي", 12, "2.3", "شركة توصيل"), ("اختبار نهائي", 12, "2.2", "مكتبة صغيرة"),
        ],
    ),
    "networks-en": dict(
        words=EN, seed=22, size=28,
        facts=("Computer Networks", "CNET 331", "Information Technology", "Example Department", "Example College", "Example University (synthetic)"),
        clos={
            "1.1": ("knowledge", "Explain the functions of the layers of the OSI and TCP/IP models", "K1", 75, "Quizzes\nMidterm Exam\nFinal Exam"),
            "1.2": ("knowledge", "Describe how common application and transport protocols work", "K2", 70, "Midterm Exam\nFinal Exam"),
            "2.1": ("skills", "Design an IP addressing plan using subnetting", "S1", 70, "Quizzes\nMidterm Exam\nFinal Exam"),
            "2.2": ("skills", "Configure routers and switches to connect networks", "S2", 65, "Lab Exam\nFinal Exam"),
            "2.3": ("skills", "Diagnose network faults using command line tools and packet captures", "S3", 65, "Lab Exam\nFinal Exam"),
            "3.1": ("values", "Work responsibly in a team and document technical work clearly", "V1", 80, "Group Project"),
        },
        assessments={"Quizzes": 10, "Midterm Examination": 20, "Lab Exam": 20, "Group Project": 10, "Final Examination": 40},
        papers={
            "Quiz 1": ("Quizzes", ["CNET 331 - Quiz 1", "Name: ______________  ID: ____________",
                "Q1. Name the seven layers of the OSI model in order and give the data unit of each of the lowest four. [10 marks]"]),
            "Quiz 2": ("Quizzes", ["CNET 331 - Quiz 2", "Name: ______________  ID: ____________",
                "Q1. An office has 50 computers. Find the smallest block that fits them inside 192.168.10.0/24 and list its first and last usable address. [10 marks]"]),
            "Midterm": ("Midterm Examination", [
                "Midterm Examination", "Time: 60 minutes. Answer all questions.",
                "Question 1 (5 marks)", "Explain what encapsulation is and show the headers added as data moves from the application down to the wire.",
                "Question 2 (5 marks)", "Describe the TCP three-way handshake, and give one reason why DNS normally uses UDP.",
                "Question 3 (10 marks)", "A company owns the block 172.16.0.0/22 and has four departments with 200, 100, 50 and 20 hosts.",
                "(a) Give the network address and the mask for each department. (7 marks)",
                "(b) Write the router commands that give the first department's gateway its address. (3 marks)",
            ]),
            "Lab Exam": ("Lab Exam", ["Lab Exam - each student works alone", [
                ["Task", "Description", "Marks"], ["1", "Create VLAN 10 and VLAN 20 on the switch and connect them through the router.", "8"],
                ["2", "PC3 cannot reach the server. Use ping, traceroute and the interface status to find out why, and write down the cause.", "8"],
                ["3", "Set a static route on R2 so that both sites can reach each other.", "4"], ["", "Total", "20"]]]),
            "CNET331 Final": ("Final Examination", [
                "Final Examination", "Time: 2 hours",
                "Q1. Compare the OSI model with the TCP/IP model: their layers, and where each one is used. (8 marks)",
                "Q2. Choose the correct answer. (10 marks)",
                "1. Which protocol gives a computer its address automatically?", "a) ARP   b) DHCP   c) ICMP   d) SMTP",
                "2. A web page is requested with:", "a) FTP   b) HTTP   c) SNMP   d) POP3",
                "3. Which field lets TCP put segments back in order?", "a) Window   b) Checksum   c) Sequence number   d) Flags",
                "4. Which protocol finds the MAC address of a known IP address?", "a) ARP   b) DNS   c) DHCP   d) TCP",
                "5. Mail is sent between servers with:", "a) IMAP   b) HTTP   c) SMTP   d) SSH",
                "Q3. Divide 10.20.0.0/16 among 30 branches of equal size. Show the mask, the number of hosts in a branch and the first three networks. (12 marks)",
                "Q4. Write the commands that set up OSPF between the three routers in the figure. (10 marks)",
                "Q5. The capture below shows the same SYN segment sent four times with no reply. What does it tell you, and which two checks would you do next? (10 marks)",
            ]),
        },
        items=[
            ("Quizzes", 10, "1.1", "seven layers"), ("Quizzes", 10, "2.1", "50 computers"),
            ("Midterm Examination", 5, "1.1", "encapsulation"), ("Midterm Examination", 5, "1.2", "three-way handshake"),
            ("Midterm Examination", 7, "2.1", "mask for each department"), ("Midterm Examination", 3, "2.2", "department's gateway"),
            ("Lab Exam", 8, "2.2", "VLAN 10"), ("Lab Exam", 8, "2.3", "PC3 cannot"), ("Lab Exam", 4, "2.2", "static route"),
            ("Group Project", 10, "3.1", "Group Project"),
            ("Final Examination", 8, "1.1", "Compare the OSI"), ("Final Examination", 10, "1.2", "Choose the correct"),
            ("Final Examination", 12, "2.1", "30 branches"), ("Final Examination", 10, "2.2", "OSPF"), ("Final Examination", 10, "2.3", "SYN segment"),
        ],
    ),
    "nursing-en": dict(
        words=EN, seed=33, size=42,
        facts=("Adult Health Nursing", "NUR 231", "Nursing", "Example Department", "Example College", "Example University (synthetic)"),
        clos={
            "1.1": ("knowledge", "Describe the causes, signs and complications of common adult health problems", "K1", 75, "Quiz, Midterm Exam, Final Exam"),
            "1.2": ("knowledge", "Explain the purpose, side effects and nursing precautions of common medications", "K2", 70, "Quiz, Midterm Exam, Final Exam"),
            "2.1": ("skills", "Assess adult patients and record the findings accurately", "S1", 70, "Midterm Exam, Clinical Evaluation"),
            "2.2": ("skills", "Prioritize nursing diagnoses and plan care for a given patient", "S2", 65, "Midterm Exam, Final Exam"),
            "2.3": ("skills", "Perform basic nursing procedures safely according to the checklist", "S3", 75, "Clinical Evaluation"),
            "3.1": ("values", "Protect patient privacy and communicate respectfully with patients and the health team", "V1", 85, "Clinical Evaluation"),
        },
        assessments={"Quiz": 10, "Midterm Exam": 25, "Clinical Evaluation": 25, "Final Exam": 40},
        papers={
            "Quiz": ("Quiz", ["Adult Health Nursing", "Q1: List four signs of hypoglycemia and two of its causes. (5 marks)",
                "Q2: State two side effects of furosemide and the electrolyte a nurse must check before giving it. (5 marks)"]),
            "NUR 231 Midterm": ("Midterm Exam", [
                "Midterm Exam (25 marks)", "Answer all the questions. Marks are shown in brackets.",
                "1) Differentiate between type 1 and type 2 diabetes in cause, onset and complications. (6)",
                "2) A patient is prescribed warfarin. Explain what it is for, which test follows its effect, and what the patient should avoid. (6)",
                "3) Mr. S, 64 years old, is admitted with shortness of breath, swollen ankles and a weight gain of 3 kg in five days.",
                "a. Which four observations would you take first, and how would you chart them? (6)",
                "b. Write two nursing diagnoses in order of priority and one goal for each. (7)",
            ]),
            "Clinical evaluation form": ("Clinical Evaluation", ["Clinical Evaluation Form", [
                ["Criterion", "Marks"], ["Takes a full health history and vital signs and writes them in the chart", "10"],
                ["Changes a sterile dressing, following every step", "8"],
                ["Introduces self, keeps the curtain closed and speaks politely to the patient and the staff", "7"], ["Total", "25"]]]),
            "Final": ("Final Exam", [
                "Final Exam", "Section A: Short answers",
                "Q1. Describe the signs and complications of left-sided heart failure. (10 marks)",
                "Q2. Explain why digoxin needs a pulse check before each dose, and name three signs of toxicity. (10 marks)",
                "Section B: Case study",
                "Q3. Mrs. A, 58, had abdominal surgery yesterday. She has pain of 8 out of 10, refuses to walk and has a temperature of 38.4. "
                "Write her care plan: two priority diagnoses, the interventions and how you will evaluate them. (18 marks)",
                "Q4. List in order the steps of inserting a urinary catheter that prevent infection. (12 marks)",
            ]),
        },
        items=[
            ("Quiz", 5, "1.1", "hypoglycemia"), ("Quiz", 5, "1.2", "furosemide"),
            ("Midterm Exam", 6, "1.1", "type 2 diabetes"), ("Midterm Exam", 6, "1.2", "warfarin"),
            ("Midterm Exam", 6, "2.1", "four observations"), ("Midterm Exam", 7, "2.2", "two nursing diagnoses"),
            ("Clinical Evaluation", 10, "2.1", "full health history"), ("Clinical Evaluation", 8, "2.3", "sterile dressing"),
            ("Clinical Evaluation", 7, "3.1", "Introduces self"),
            ("Final Exam", 10, "1.1", "left-sided heart failure"), ("Final Exam", 10, "1.2", "digoxin"),
            ("Final Exam", 18, "2.2", "care plan"), ("Final Exam", 12, "2.3", "urinary catheter"),
        ],
    ),
}  # fmt: skip
